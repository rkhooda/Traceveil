"""Explicitly cache the pinned detector weights; API startup never downloads models."""

from huggingface_hub import snapshot_download

from app.core.config import get_settings


def main() -> None:
    settings = get_settings()
    path = snapshot_download(
        repo_id=settings.ai_detection_model_id,
        revision=settings.ai_detection_model_revision,
        cache_dir=str(settings.ai_detection_cache_dir),
    )
    print(f"Cached {settings.ai_detection_model_id} at the configured revision.")
    print(f"Local model cache directory: {path}")


if __name__ == "__main__":
    main()
