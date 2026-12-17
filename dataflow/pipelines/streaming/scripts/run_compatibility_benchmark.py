"""Run the fictional matching benchmark; default is credential-free smoke mode."""
import argparse
import json
from pathlib import Path

from ..utils.compatibility_benchmark import provider_models, run_benchmark, smoke_models

FIXTURE = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "compatibility_benchmark.json"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider-models", action="store_true",
                        help="Opt in to paid model API calls on the bundled fictional profiles")
    parser.add_argument("--instructions-file", type=Path,
                        help="Local text copy of the production ranking instructions")
    parser.add_argument("--rerank-model", default="gpt-6-luna")
    parser.add_argument("--rerank-effort", default="none", choices=("none", "low", "medium"))
    parser.add_argument("--rerank-temperature", type=float, default=0.3)
    parser.add_argument("--rerank-max-tokens", type=int, default=4096)
    parser.add_argument("--k", type=int, default=3)
    parser.add_argument("--top-k", type=int, default=20)
    parser.add_argument("--rerank-top-n", type=int, default=10)
    parser.add_argument("--preference-weight", type=float, default=1.0)
    parser.add_argument("--attribute-weight", type=float, default=0.4)
    args = parser.parse_args()
    if args.provider_models and not args.instructions_file:
        parser.error("--provider-models requires --instructions-file")
    if not args.provider_models and args.instructions_file:
        parser.error("--instructions-file requires --provider-models")
    fixture = json.loads(FIXTURE.read_text(encoding="utf-8"))
    models = (provider_models(args.instructions_file.read_text(encoding="utf-8"), args.rerank_model)
              if args.provider_models else smoke_models())
    result = run_benchmark(fixture, models, k=args.k, top_k=args.top_k,
                           rerank_top_n=args.rerank_top_n, preference_weight=args.preference_weight,
                           attribute_weight=args.attribute_weight, rerank_model=args.rerank_model,
                           rerank_effort=args.rerank_effort, rerank_temperature=args.rerank_temperature,
                           rerank_max_tokens=args.rerank_max_tokens)
    print(json.dumps(result, indent=2, allow_nan=False))
    metrics = result["final"]["metrics"]
    return int(bool(metrics["retrieval_hard_violations"] or metrics["ranking_hard_violations"]))


if __name__ == "__main__":
    raise SystemExit(main())
