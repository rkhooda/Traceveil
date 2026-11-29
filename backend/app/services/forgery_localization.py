"""Spatial localization from measured recompression and high-pass residuals."""
import io
import time
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter, UnidentifiedImageError

from app.schemas.investigation import ForgeryLocalizationResponse, LocalizedRegion

ANALYSIS_TYPE = "classical-spatial-localization-v1"
METHOD = "32px grid of Q90 JPEG residual means and median-filter residual variances; robust MAD normalization"


class ForgeryLocalizationError(RuntimeError):
    pass


def _robust_positive_z(values: np.ndarray) -> np.ndarray:
    median = float(np.median(values))
    mad = float(np.median(np.abs(values - median)))
    scale = 1.4826 * mad
    if scale <= 1e-8:
        scale = float(np.std(values))
    if scale <= 1e-8:
        return np.zeros_like(values, dtype=np.float32)
    return np.maximum((values - median) / scale, 0).astype(np.float32)


def _components(mask: np.ndarray) -> list[list[tuple[int, int]]]:
    h, w = mask.shape
    seen = set(); groups = []
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or (y, x) in seen: continue
            todo = [(y, x)]; seen.add((y, x)); group = []
            while todo:
                cy, cx = todo.pop(); group.append((cy, cx))
                for ny, nx in ((cy-1,cx),(cy+1,cx),(cy,cx-1),(cy,cx+1)):
                    if 0 <= ny < h and 0 <= nx < w and mask[ny,nx] and (ny,nx) not in seen:
                        seen.add((ny,nx)); todo.append((ny,nx))
            groups.append(group)
    return groups


def localize_forgery(*, investigation_id: str, path: Path, artifact_dir: Path) -> ForgeryLocalizationResponse:
    started = time.perf_counter()
    try:
        with Image.open(path) as src:
            fmt = src.format
            if fmt not in {"JPEG", "PNG", "WEBP"}: raise ForgeryLocalizationError("The stored image uses an unsupported format.")
            src.load(); rgb = src.convert("RGB")
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ForgeryLocalizationError("The stored original could not be decoded for localization.") from exc
    try:
        width, height = rgb.size
        if width * height > 40_000_000: raise ForgeryLocalizationError("Image dimensions exceed the localization limit.")
        buffer = io.BytesIO(); rgb.save(buffer, format="JPEG", quality=90); buffer.seek(0)
        with Image.open(buffer) as recompressed:
            ela = np.abs(np.asarray(rgb, dtype=np.float32) - np.asarray(recompressed.convert("RGB"), dtype=np.float32)).mean(axis=2)
        gray_img = rgb.convert("L"); gray = np.asarray(gray_img, dtype=np.float32)
        highpass = gray - np.asarray(gray_img.filter(ImageFilter.MedianFilter(3)), dtype=np.float32)
        step = 32
        gh, gw = (height + step - 1)//step, (width + step - 1)//step
        ela_map = np.zeros((gh, gw), dtype=np.float32); noise_map = np.zeros_like(ela_map)
        for gy in range(gh):
            for gx in range(gw):
                y0,x0=gy*step,gx*step; y1,x1=min(y0+step,height),min(x0+step,width)
                ela_map[gy,gx] = float(ela[y0:y1,x0:x1].mean())
                noise_map[gy,gx] = float(np.var(highpass[y0:y1,x0:x1]))
        ez, nz = _robust_positive_z(ela_map), _robust_positive_z(noise_map)
        # Complementary nonnegative robust deviations, equal weighted; cap for stable display.
        combined = np.minimum((np.minimum(ez, 6) + np.minimum(nz, 6)) / 12.0, 1.0)
        peaks = np.maximum(ez, nz)
        # A region is reported only for spatial outliers, not simply because every cell is noisy.
        mask = peaks >= 3.0
        groups = [g for g in _components(mask) if len(g) >= 2]
        regions = []
        for group in sorted(groups, key=lambda g: max(float(peaks[y,x]) for y,x in g), reverse=True)[:12]:
            ys=[p[0] for p in group]; xs=[p[1] for p in group]
            x,y=min(xs)*step,min(ys)*step; x2=min((max(xs)+1)*step,width); y2=min((max(ys)+1)*step,height)
            signal = "ELA recompression residual" if np.mean([ez[a,b] for a,b in group]) >= np.mean([nz[a,b] for a,b in group]) else "local noise variance"
            strength = min(1.0, max(float(peaks[a,b]) for a,b in group)/6)
            regions.append(LocalizedRegion(x=x,y=y,width=x2-x,height=y2-y,relative_intensity=round(strength,4),signal_type=signal))
        peak = float(combined.max()) if combined.size else 0.0
        anomalous = (peaks >= 3.0)
        area_ratio = float(anomalous.sum()) / float(anomalous.size or 1)
        significant = bool(regions and peak >= 0.25 and area_ratio >= 0.01)
        # Bilinear upsample grid. Transparent low-signal pixels avoid presenting a uniformly hot map.
        scaled = np.asarray(Image.fromarray(np.uint8(np.clip(combined*255,0,255))).resize((width,height), Image.Resampling.BILINEAR), dtype=np.uint8)
        t = scaled.astype(np.float32)/255
        rgba = np.zeros((height,width,4),dtype=np.uint8)
        rgba[:,:,0] = np.clip(255*np.minimum(1,2*t),0,255).astype(np.uint8)
        rgba[:,:,1] = np.clip(255*np.maximum(0,1-abs(2*t-1)),0,255).astype(np.uint8)
        rgba[:,:,2] = np.clip(255*np.maximum(0,1-2*t),0,255).astype(np.uint8)
        rgba[:,:,3] = np.where(t >= 0.15, np.clip(40+160*t,0,200), 0).astype(np.uint8)
        artifact_dir.mkdir(parents=True,exist_ok=True)
        filename=f"{investigation_id}.png"
        Image.fromarray(rgba).save(artifact_dir/filename,format="PNG",optimize=True)
        caveat = "The source is lossless/differently encoded; ELA is response to controlled Q90 JPEG conversion, not proof of past recompression." if fmt != "JPEG" else "JPEG history, quality, resizing, and later recompression can alter ELA residuals."
        findings = [f"Maps show the spatial distribution of Q90 JPEG residual means and local variance of grayscale minus 3x3 median residuals on a {step}px grid.",
                    f"{len(regions)} concentrated region cluster(s) passed the robust outlier rule; {area_ratio:.1%} of grid cells exceeded 3 robust deviations." if significant else "No concentrated, high-signal region cluster passed the reporting criteria; the map may be low-signal or spatially diffuse.", caveat]
        limitations=["Highlighted areas indicate compression or local residual anomalies, not conclusive proof of tampering.",
                     "High-contrast edges, text, saturated highlights, natural texture, denoising, sharpening, resizing, and social-media recompression can raise residuals.",
                     "The 32px grid and bilinear display are coarse image-level evidence; this method does not identify the editing operation or establish authenticity.",
                     "Copy-move matches are not independently localized by geometric verification in this version."]
        return ForgeryLocalizationResponse(investigation_id=investigation_id,analysis_type=ANALYSIS_TYPE,localization_method=METHOD,
            source_format=fmt,image_width=width,image_height=height,heatmap_filename=filename,has_significant_localization=significant,
            peak_anomaly_score=round(peak,4),anomalous_area_ratio=round(area_ratio,4),detected_regions=regions,findings=findings,
            limitations=limitations,analysis_timestamp=datetime.now(timezone.utc),duration_ms=round((time.perf_counter()-started)*1000,1),status="completed")
    except ForgeryLocalizationError: raise
    except Exception as exc: raise ForgeryLocalizationError("Forgery localization could not be completed for this image.") from exc
