"""Deterministic, image-level manipulation indicators (not a calibrated classifier)."""
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageFilter, UnidentifiedImageError

from app.schemas.investigation import ManipulationDetectionResponse

ANALYSIS_TYPE = "classical-manipulation-indicators-v1"
METHOD_VERSION = "1.0"


class ManipulationAnalysisError(RuntimeError):
    pass


def _blocks(values: np.ndarray, size: int = 32) -> list[np.ndarray]:
    h, w = values.shape[:2]
    return [values[y:min(y+size,h), x:min(x+size,w)] for y in range(0,h,size) for x in range(0,w,size)
            if min(y+size,h)-y >= 8 and min(x+size,w)-x >= 8]


def interpret_indicator_score(score: float) -> str:
    """Apply the documented 0.45 review threshold; this is not a probability."""
    if not np.isfinite(score) or not 0 <= score <= 1:
        raise ValueError("Indicator score must be finite and between zero and one.")
    return "elevated_manipulation_indicators" if score >= 0.45 else "low_manipulation_indicators"


def analyze_manipulation(*, investigation_id: str, path: Path) -> ManipulationDetectionResponse:
    started = time.perf_counter()
    try:
        with Image.open(path) as source:
            fmt = source.format
            if fmt not in {"JPEG", "PNG", "WEBP"}:
                raise ManipulationAnalysisError("The stored image uses an unsupported format.")
            source.load()
            rgb = source.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ManipulationAnalysisError("The stored original could not be decoded for manipulation analysis.") from exc
    try:
        pixels = np.asarray(rgb, dtype=np.float32)
        # Controlled Q=90 re-encoding only in memory; source file is never written or changed.
        import io
        buffer = io.BytesIO()
        rgb.save(buffer, format="JPEG", quality=90)
        buffer.seek(0)
        with Image.open(buffer) as encoded:
            residual = np.abs(pixels - np.asarray(encoded.convert("RGB"), dtype=np.float32)).mean(axis=2)
        eb = _blocks(residual)
        means = np.asarray([float(x.mean()) for x in eb])
        overall = float(residual.mean())
        std = float(residual.std())
        ela = {"recompression_quality": 90, "mean_absolute_error": round(overall, 4),
               "residual_standard_deviation": round(std, 4), "maximum_residual": round(float(residual.max()), 2),
               "high_residual_block_ratio": round(float(np.mean(means > max(overall * 2, overall + 3))), 4) if len(means) else 0.0,
               "regional_variance_disparity": round(float(np.std(means) / (np.mean(means) + 1e-9)), 4) if len(means) else 0.0,
               "block_size_px": 32}
        gray = np.asarray(rgb.convert("L"), dtype=np.float32)
        # High-pass residual relative to a 3x3 median; compare variance over 32px blocks.
        smooth = np.asarray(rgb.convert("L").filter(ImageFilter.MedianFilter(3)), dtype=np.float32)
        noise = gray - smooth
        nb = _blocks(noise)
        variances = np.asarray([float(np.var(x)) for x in nb])
        med = float(np.median(variances)) if len(variances) else 0.0
        mad = float(np.median(np.abs(variances - med))) if len(variances) else 0.0
        outlier_ratio = float(np.mean(np.abs(variances-med) > max(3 * 1.4826 * mad, 1e-6))) if len(variances) else 0.0
        noise_cv = float(np.std(variances) / (np.mean(variances)+1e-9)) if len(variances) else 0.0
        noise_metrics = {"block_size_px": 32, "block_count": len(variances), "median_residual_variance": round(med, 4),
                         "variance_coefficient_of_variation": round(noise_cv, 4), "robust_outlier_block_ratio": round(outlier_ratio, 4),
                         "residual_method": "grayscale minus 3x3 median-filter output"}
        # Exact/near-exact 16x16 normalized patch descriptors; spatially separated duplicates only.
        # Downsampled 4x4 mean descriptor and quantization makes the check lightweight/deterministic.
        patch = 16
        h, w = gray.shape
        descriptors = {}
        matches = 0
        for y in range(0, max(1, h-patch+1), patch):
            for x in range(0, max(1, w-patch+1), patch):
                tile = gray[y:y+patch, x:x+patch]
                if tile.shape != (patch, patch):
                    continue
                small = np.asarray(Image.fromarray(tile).resize((4,4), Image.Resampling.BOX), dtype=np.float32)
                norm = small - float(small.mean())
                scale = float(np.sqrt(np.mean(norm**2)))
                if scale < 2: continue
                key = tuple(np.rint(norm / max(scale, 1) * 3).astype(np.int8).flat)
                for px, py in descriptors.get(key, []):
                    if abs(x-px) >= 32 or abs(y-py) >= 32:
                        matches += 1
                descriptors.setdefault(key, []).append((x,y))
        patch_count = sum(len(v) for v in descriptors.values())
        match_ratio = matches / max(patch_count, 1)
        copy_score = min(1.0, match_ratio * 8)
        copy_metrics = {"patch_size_px": patch, "descriptor_grid": "4x4 normalized intensity means",
                        "spatial_separation_px": 32, "duplicate_pair_count": matches,
                        "duplicate_pair_ratio": round(match_ratio, 4), "indicator_score": round(copy_score, 4),
                        "interpretation": "Potential repeated patches; repetitive natural texture can produce matches."}
        # Transparent indicator aggregation: three bounded heuristic components with equal weight.
        ela_score = min(1.0, ela["regional_variance_disparity"] / 1.5)
        noise_score = min(1.0, noise_cv / 2.0)
        composite = round((ela_score + noise_score + copy_score) / 3, 4)
        assessment = interpret_indicator_score(composite)
        caveats = []
        if fmt != "JPEG": caveats.append(f"Source is {fmt}; it is lossless or differently encoded, so JPEG ELA values reflect the controlled conversion and are not evidence of editing by themselves.")
        if fmt == "JPEG": caveats.append("JPEG ELA is influenced by prior compression quality, resizing, and later recompression.")
        caveats.append("Small images or images with too few valid patches may yield weak block statistics.")
        findings = [f"Q=90 JPEG recompression residual mean was {overall:.3f} intensity levels; regional high-residual block ratio was {ela['high_residual_block_ratio']:.3f}.",
                    f"Median-filter high-pass residual variance CV across {len(variances)} blocks was {noise_cv:.3f}; this is a consistency measure, not a sensor fingerprint match.",
                    f"The block check found {matches} spatially separated repeated descriptor pairs."]
        limitations = ["Indicators are deterministic heuristics, not calibrated probabilities and cannot prove authenticity or manipulation.",
                       "Social-media recompression, resizing, denoising, sharpening, and ordinary editing can alter ELA and residual statistics.",
                       "Natural repeated patterns such as bricks, foliage, windows, and fences can trigger copy-move matches; descriptor matches are not geometric proof.",
                       "This image-level analysis does not localize or display suspected regions."]
        return ManipulationDetectionResponse(investigation_id=investigation_id, analysis_type=ANALYSIS_TYPE,
            assessment=assessment, composite_indicator_score=composite, ela_metrics=ela, noise_consistency_metrics=noise_metrics,
            copy_move_metrics=copy_metrics, format_caveats=caveats, findings=findings, limitations=limitations,
            method_version=METHOD_VERSION, analyzed_at=datetime.now(timezone.utc),
            inference_duration_ms=round((time.perf_counter()-started)*1000, 1), status="completed")
    except ManipulationAnalysisError:
        raise
    except Exception as exc:
        raise ManipulationAnalysisError("Manipulation analysis could not be completed for this image.") from exc
