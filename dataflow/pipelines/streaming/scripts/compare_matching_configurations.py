"""Compare retrieval/weight/shortlist configurations without changing production."""
import argparse
import json
from pathlib import Path

from .run_compatibility_benchmark import FIXTURE
from ..utils.compatibility_benchmark import provider_models, smoke_models
from ..utils.matching_experiments import run_experiments

HOLDOUT = FIXTURE.with_name("compatibility_holdout.json")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-models", action="store_true")
    parser.add_argument("--instructions-file", type=Path)
    parser.add_argument("--rerank-model", default="gpt-4o-mini")
    parser.add_argument("--max-model-calls", type=int,
                        help="Required logical call budget for paid experiments; not a dollar limit")
    parser.add_argument("--k", type=int, default=3)
    args = parser.parse_args()
    if args.provider_models and (not args.instructions_file or not args.max_model_calls):
        parser.error("Provider experiments require instructions and --max-model-calls")
    if args.instructions_file and not args.provider_models:
        parser.error("--instructions-file requires --provider-models")
    if args.max_model_calls is not None and args.max_model_calls < 1:
        parser.error("--max-model-calls must be positive")
    if args.k < 1:
        parser.error("--k must be positive")
    development = json.loads(FIXTURE.read_text(encoding="utf-8"))
    holdout = json.loads(HOLDOUT.read_text(encoding="utf-8"))
    models = (provider_models(args.instructions_file.read_text(encoding="utf-8"), args.rerank_model)
              if args.provider_models else smoke_models())
    report = run_experiments(development, holdout, models, k=args.k,
                             max_model_calls=args.max_model_calls)
    print(json.dumps(report, indent=2, allow_nan=False))
    return int(report["hard_failure"])


if __name__ == "__main__":
    raise SystemExit(main())
