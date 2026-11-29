"""Run a reproducible local evaluation over a user-provided, licensed image set.

Expected directories: dataset/real/ and dataset/ai-generated/. No dataset is included.
"""

import argparse
from pathlib import Path

from app.core.config import get_settings
from app.services.ai_detection import SmaugDetector

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--threshold", type=float, default=0.5)
    arguments = parser.parse_args()
    if not 0 < arguments.threshold < 1:
        parser.error("--threshold must be between 0 and 1")
    samples = []
    for folder, target in (("real", 0), ("ai-generated", 1)):
        directory = arguments.dataset / folder
        if not directory.is_dir():
            parser.error(f"missing required directory: {directory}")
        samples.extend((path, target) for path in sorted(directory.rglob("*")) if path.suffix.lower() in EXTENSIONS)
    if not samples or not any(target == 0 for _, target in samples) or not any(target == 1 for _, target in samples):
        parser.error("dataset must contain at least one supported image in each class directory")

    detector = SmaugDetector(get_settings())
    matrix = [[0, 0], [0, 0]]  # rows are actual [real, AI], columns are predicted [real, AI]
    for index, (path, target) in enumerate(samples, 1):
        result = detector.detect(investigation_id=f"eval-{index}", path=path)
        predicted = int(result.ai_generated_score >= arguments.threshold)
        matrix[target][predicted] += 1
        print(f"{index}/{len(samples)} completed")

    true_negative, false_positive = matrix[0]
    false_negative, true_positive = matrix[1]
    total = sum(sum(row) for row in matrix)
    precision = true_positive / (true_positive + false_positive) if true_positive + false_positive else 0.0
    recall = true_positive / (true_positive + false_negative) if true_positive + false_negative else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    print(f"Images: {total}; threshold: {arguments.threshold:.3f}")
    print(f"Confusion matrix [[TN, FP], [FN, TP]]: [[{true_negative}, {false_positive}], [{false_negative}, {true_positive}]]")
    print(f"Accuracy: {(true_positive + true_negative) / total:.4f}")
    print(f"Precision: {precision:.4f}; recall: {recall:.4f}; F1: {f1:.4f}")
    print("Use separate, representative images; these metrics do not establish general reliability.")


if __name__ == "__main__":
    main()
