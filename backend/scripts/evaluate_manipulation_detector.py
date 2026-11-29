"""Evaluate the deterministic indicator using local authentic/ and manipulated/ folders."""
import argparse
from pathlib import Path
from collections import Counter

from app.services.manipulation_detection import analyze_manipulation

EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path, help="Directory containing authentic/ and manipulated/")
    parser.add_argument("--threshold", type=float, default=0.45, help="Indicator threshold for elevated assessment")
    args = parser.parse_args()
    if not 0 <= args.threshold <= 1:
        parser.error("--threshold must be in [0,1]")
    confusion = Counter(); formats = Counter()
    for label, expected in (("authentic", 0), ("manipulated", 1)):
        folder = args.dataset / label
        if not folder.is_dir(): parser.error(f"Missing directory: {folder}")
        for path in sorted(p for p in folder.rglob("*") if p.suffix.lower() in EXTENSIONS):
            try:
                report = analyze_manipulation(investigation_id="evaluation", path=path)
                predicted = int(report.composite_indicator_score >= args.threshold)
                confusion[(expected, predicted)] += 1
                formats[(label, path.suffix.lower())] += 1
            except Exception as exc:
                print(f"Skipped {path.name}: {exc}")
    tp, tn = confusion[(1,1)], confusion[(0,0)]
    fp, fn = confusion[(0,1)], confusion[(1,0)]
    total = tp+tn+fp+fn
    precision = tp/(tp+fp) if tp+fp else 0
    recall = tp/(tp+fn) if tp+fn else 0
    print(f"Samples: {total}; threshold: {args.threshold:.3f}")
    print(f"Accuracy: {(tp+tn)/total if total else 0:.4f}; precision: {precision:.4f}; recall: {recall:.4f}; F1: {2*precision*recall/(precision+recall) if precision+recall else 0:.4f}")
    print(f"Confusion matrix (actual rows authentic, manipulated; predicted columns low, elevated): [[{tn}, {fp}], [{fn}, {tp}]]")
    print("Format breakdown:")
    for key, count in sorted(formats.items()): print(f"  {key[0]} {key[1]}: {count}")

if __name__ == "__main__": main()
