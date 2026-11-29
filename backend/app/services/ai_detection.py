"""Local inference adapter for the pinned Smaug AI Image Detector release."""

import math
import threading
import time
import warnings
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from PIL import Image, ImageOps, UnidentifiedImageError

from app.core.config import Settings
from app.schemas.investigation import AIDetectionResponse

ANALYSIS_TYPE = "smaug-ai-image-detection-v1"
MODEL_ID = "abacusai/Smaug-AI-Image-Detector"
MODEL_REVISION = "c7c95951e04a87b884a4ad479401b1128c3903bd"
CROP_SIZE = 528
RESIZE_SIDE = 576


class ModelUnavailableError(RuntimeError):
    """Optional model weights or runtime dependencies are unavailable."""


class DetectionInferenceError(RuntimeError):
    """The selected image could not be analyzed by the detector."""


def interpret_ai_score(
    ai_score: float,
    threshold: float = 0.5,
    inconclusive_margin: float = 0.05,
) -> str:
    """Apply Smaug's documented 0.5 threshold with an explicit tie band."""
    if not math.isfinite(ai_score) or not 0 <= ai_score <= 1:
        raise ValueError("Model score must be a finite number between zero and one.")
    if not 0 < threshold < 1 or not 0 <= inconclusive_margin < 0.5:
        raise ValueError("Invalid detector decision settings.")
    if abs(ai_score - threshold) <= inconclusive_margin + 1e-12:
        return "inconclusive"
    return "ai_generated" if ai_score > threshold else "photographic"


def _image_views(image: Image.Image) -> list[Image.Image]:
    """Match the model author's three-view preprocessing without altering disk bytes."""
    image = ImageOps.exif_transpose(image).convert("RGB")
    width, height = image.size
    if min(width, height) > RESIZE_SIDE:
        scale = RESIZE_SIDE / min(width, height)
        image = image.resize((round(width * scale), round(height * scale)), Image.Resampling.LANCZOS)
    elif min(width, height) < CROP_SIZE:
        scale = CROP_SIZE / min(width, height)
        image = image.resize((math.ceil(width * scale), math.ceil(height * scale)), Image.Resampling.BICUBIC)
    width, height = image.size
    center_x, center_y = (width - CROP_SIZE) // 2, (height - CROP_SIZE) // 2
    if width >= height:
        bounds = [(x, center_y, x + CROP_SIZE, center_y + CROP_SIZE) for x in (0, center_x, width - CROP_SIZE)]
    else:
        bounds = [(center_x, y, center_x + CROP_SIZE, y + CROP_SIZE) for y in (0, center_y, height - CROP_SIZE)]
    return [image.crop(box) for box in bounds]


class SmaugDetector:
    """Lazy, serialized local model runner; downloading weights is an operator action."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._load_lock = threading.Lock()
        self._inference_lock = threading.Lock()
        self._model: Any = None
        self._torch: Any = None
        self._loaded_revision: Optional[str] = None

    def _load_model(self) -> tuple[Any, Any]:
        if self._model is not None:
            return self._model, self._torch
        with self._load_lock:
            if self._model is not None:
                return self._model, self._torch
            try:
                import torch
                from sentence_transformers import SentenceTransformer
                from huggingface_hub import snapshot_download

                if self.settings.ai_detection_model_id != MODEL_ID:
                    raise ValueError("This adapter supports only the configured Smaug model family")

                if self.settings.ai_detection_model_path:
                    model_path = self.settings.ai_detection_model_path.expanduser().resolve()
                    if not model_path.is_dir():
                        raise FileNotFoundError
                    revision = self.settings.ai_detection_model_revision
                else:
                    model_path = Path(snapshot_download(
                        repo_id=self.settings.ai_detection_model_id,
                        revision=self.settings.ai_detection_model_revision,
                        cache_dir=str(self.settings.ai_detection_cache_dir),
                        local_files_only=True,
                    ))
                    revision = self.settings.ai_detection_model_revision

                device = self.settings.ai_detection_device.lower()
                if device == "auto":
                    device = "cuda" if torch.cuda.is_available() else (
                        "mps" if hasattr(torch.backends, "mps") and torch.backends.mps.is_available() else "cpu"
                    )
                if device not in {"cpu", "cuda", "mps"}:
                    raise ValueError("Unsupported device setting")
                if device == "cuda" and not torch.cuda.is_available():
                    raise ValueError("Configured CUDA device is unavailable")
                if device == "mps" and not (hasattr(torch.backends, "mps") and torch.backends.mps.is_available()):
                    raise ValueError("Configured MPS device is unavailable")

                model = SentenceTransformer(
                    str(model_path),
                    device=device,
                    config_kwargs={"audio_config": None},
                    model_kwargs={"torch_dtype": torch.bfloat16 if device == "cuda" else torch.float32},
                    local_files_only=True,
                )
                processor = model[0].processor.image_processor
                processor.max_soft_tokens = 140
                processor.image_seq_length = 140
            except Exception as error:
                # Never leak environment paths, credentials, or library stack details to API callers.
                raise ModelUnavailableError(
                    "AI detection model is unavailable. Install the optional AI dependencies and download the pinned weights."
                ) from error
            self._model, self._torch, self._loaded_revision = model, torch, revision
            return model, torch

    def model_available(self) -> bool:
        """Check whether local weights exist without network access or loading them."""
        if self.settings.ai_detection_model_path:
            return self.settings.ai_detection_model_path.expanduser().is_dir()
        try:
            from huggingface_hub import snapshot_download

            snapshot_download(
                repo_id=self.settings.ai_detection_model_id,
                revision=self.settings.ai_detection_model_revision,
                cache_dir=str(self.settings.ai_detection_cache_dir),
                local_files_only=True,
            )
            return True
        except Exception:
            return False

    def detect(self, *, investigation_id: str, path: Path) -> AIDetectionResponse:
        margin = self.settings.ai_detection_inconclusive_margin
        if not math.isfinite(margin) or not 0 <= margin < 0.5:
            raise ModelUnavailableError("AI detection configuration is invalid. Check the inconclusive margin setting.")
        started = time.perf_counter()
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("error", Image.DecompressionBombWarning)
                with Image.open(path) as original:
                    if original.format not in {"JPEG", "PNG", "WEBP"}:
                        raise DetectionInferenceError("The stored image uses an unsupported format.")
                    original.load()
                    views = _image_views(original)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError, Image.DecompressionBombWarning) as error:
            raise DetectionInferenceError("The stored original could not be decoded for AI detection.") from error

        model, torch = self._load_model()
        try:
            with self._inference_lock, torch.inference_mode():
                crop_logits = model.encode(
                    [{"image": view} for view in views],
                    convert_to_tensor=True,
                    show_progress_bar=False,
                ).float().reshape(-1)
                # Smaug documents averaging the crop logits before applying sigmoid.
                ai_score = float(torch.sigmoid(crop_logits.mean()).item())
            if not math.isfinite(ai_score):
                raise ValueError("Non-finite model score")
        except Exception as error:
            raise DetectionInferenceError("AI detection inference failed. The original image is unchanged; you can retry.") from error

        threshold = 0.5
        predicted = interpret_ai_score(ai_score, threshold, margin)
        return AIDetectionResponse(
            investigation_id=investigation_id,
            analysis_type=ANALYSIS_TYPE,
            model_id=self.settings.ai_detection_model_id,
            model_revision=self._loaded_revision or self.settings.ai_detection_model_revision,
            predicted_class=predicted,
            ai_generated_score=round(ai_score, 6),
            photographic_score=round(1 - ai_score, 6),
            decision_threshold=threshold,
            inconclusive_margin=margin,
            analyzed_at=datetime.now(timezone.utc),
            inference_duration_ms=round((time.perf_counter() - started) * 1000, 1),
            status="completed",
        )
