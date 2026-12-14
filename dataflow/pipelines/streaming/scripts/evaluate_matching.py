"""Score recorded retrieval and ranking outputs; never contact cloud services."""
import argparse
import json
from pathlib import Path

from ..utils.matching_evaluation import evaluate_dataset


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dataset", type=Path)
    parser.add_argument("--k", type=int, default=5)
    args = parser.parse_args()
    data = json.loads(args.dataset.read_text(encoding="utf-8"))
    if data.get("label_kind") not in ("synthetic", "human_reviewed"):
        raise ValueError("Explicit label provenance required")
    result = evaluate_dataset(data["cases"], args.k)
    result["label_kind"] = data["label_kind"]
    print(json.dumps(result, indent=2, allow_nan=False))
    # A hard exclusion in final ranking is never an acceptable release result.
    return int(result["metrics"]["ranking_hard_violations"] > 0)


if __name__ == "__main__":
    raise SystemExit(main())
