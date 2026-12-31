"""isxml — WO52 pipeline CLI.

Verbs: validate (M0), plan + gate (M2). plan prints the exact,
budget-guarded job argv per executing stage and never launches; gate
evaluates machine-checkable gates and exits nonzero on any failure.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from pipeline.contracts import load_recipe, validate_recipe_dir
from pipeline.gates import evaluate, load_registry_baseline
from pipeline.planner import DEFAULT_CORPORA_DIR, plan_stage
from pipeline.runner import Runner

REPO_ROOT = Path(__file__).resolve().parents[2]


def _recipes_dir(args: argparse.Namespace) -> Path:
    return getattr(args, "recipes", None) or (REPO_ROOT / "recipes")


def _find_recipe(path: Path, recipe_id: str) -> Path:
    candidate = path / f"{recipe_id}.yaml"
    if not candidate.is_file():
        raise SystemExit(f"recipe not found: {candidate}")
    return candidate


def cmd_validate(args: argparse.Namespace) -> int:
    problems = validate_recipe_dir(args.recipes, args.corpora)
    hard = [p for p in problems if "owner review" not in p]
    for p in problems:
        mark = "FAIL" if "owner review" not in p else "BLOCKED"
        print(f"{mark} {p}", file=sys.stderr)
    print(f"{len(hard)} problem(s), {len(problems) - len(hard)} owner-blocked")
    return 1 if hard else 0


def cmd_plan(args: argparse.Namespace) -> int:
    recipe = load_recipe(_find_recipe(_recipes_dir(args), args.recipe))
    runner = Runner()
    rc = 0
    for stage in recipe.stages:
        spec = plan_stage(
            recipe,
            stage,
            run=args.run,
            corpora_dir=args.corpora,
            flavor=args.flavor,
        )
        if spec is None:
            print(f"# {stage.stage}: metadata stage — no job")
            continue
        print(f"# {stage.stage}:")
        runner.launch(spec, dry_run=True)
    return rc


def cmd_gate(args: argparse.Namespace) -> int:
    recipe = load_recipe(_find_recipe(_recipes_dir(args), args.recipe))
    metrics = (
        json.loads(Path(args.metrics).read_text(encoding="utf-8"))
        if args.metrics
        else None
    )
    parity = (
        json.loads(Path(args.parity).read_text(encoding="utf-8"))
        if args.parity
        else None
    )
    registry = None
    if args.registry:
        try:
            registry = load_registry_baseline(args.registry)
        except (OSError, ValueError) as e:
            raise SystemExit(f"registry: {e}") from e
    results = evaluate(
        recipe,
        args.corpora,
        metrics=metrics,
        parity=parity,
        conformance_path=args.conformance,
        registry=registry,
    )
    failed = False
    for g in results:
        mark = "PASS" if g.passed else "FAIL"
        print(f"{mark} {g.name}: {g.detail}")
        failed = failed or not g.passed
    return 1 if failed else 0


def cmd_conformance(args: argparse.Namespace) -> int:
    from pipeline.conformance import load_vectors, ort_single_row_decoder, run_conformance

    vectors = load_vectors(args.vectors)
    res = run_conformance(vectors, ort_single_row_decoder(args.zip))
    for m in res.mismatches[:10]:
        print(
            f"MISMATCH [{m['index']}] src={m['src']!r} "
            f"expected={m['expected']!r} got={m['got']!r}",
            file=sys.stderr,
        )
    print(
        f"{'PASS' if res.passed else 'FAIL'} conformance {res.model}: "
        f"{res.checked - len(res.mismatches)}/{res.checked} byte-exact"
    )
    return 0 if res.passed else 1


def cmd_housekeeper(args: argparse.Namespace) -> int:
    """Live bucket inventory + prune plan. Classify-only: this verb
    cannot delete anything (WO56 law) — the plan it prints is the
    input to a separate, owner-authorized execution step."""
    import os

    from huggingface_hub import HfFileSystem

    from pipeline.housekeeper import inventory, prune_plan

    fs = HfFileSystem(token=os.environ.get("HF_TOKEN"))
    runs = {}
    for f in fs.ls(args.bucket):
        name = f["name"].rsplit("/", 1)[-1]
        if name.startswith(args.prefix):
            runs[name] = fs.ls(f["name"])
    inv = inventory(runs)
    for r in inv:
        status = "complete" if r.complete else "IN-FLIGHT"
        notes = ("; ".join(r.notes)) if r.notes else ""
        print(f"{r.name:40s} {status:10s} {r.files:4d} files "
              f"{r.bytes / 1e9:6.2f} GB  {notes}")
    plan = prune_plan(inv)
    print(f"\nprune plan: {len(plan)} candidate(s) "
          "(DRY-RUN — execution is owner-authorized, this verb cannot delete):")
    for p in plan:
        print(" ", p)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="isxml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="validate corpora/ + recipes/ contracts")
    v.add_argument("--recipes", type=Path, default=REPO_ROOT / "recipes")
    v.add_argument("--corpora", type=Path, default=DEFAULT_CORPORA_DIR)
    v.set_defaults(fn=cmd_validate)

    p = sub.add_parser("plan", help="print the exact job argv per stage (no launch)")
    p.add_argument("recipe", help="recipe id (e.g. urd-diac)")
    p.add_argument("--run", required=True, help="run directory name on the bucket")
    p.add_argument("--flavor", default="a100-large")
    p.add_argument("--recipes", type=Path, default=REPO_ROOT / "recipes")
    p.add_argument("--corpora", type=Path, default=DEFAULT_CORPORA_DIR)
    p.set_defaults(fn=cmd_plan)

    g = sub.add_parser("gate", help="evaluate quality/parity/license gates")
    g.add_argument("recipe", help="recipe id (e.g. urd-diac)")
    g.add_argument("--metrics", help="metrics JSON file (e.g. {\"cer\": 0.0352})")
    g.add_argument("--parity", help="parity JSON file (single-row + three-way)")
    g.add_argument(
        "--conformance",
        type=Path,
        help="conformance vectors JSON file for the model "
        "(e.g. conformance/fas-diac-base-vectors.json)",
    )
    g.add_argument(
        "--registry",
        type=Path,
        help="regression baseline source: models.yaml-shaped index or a "
        "{<recipe-id>: {best: {<metric>: <value>}}} YAML/JSON mapping",
    )
    g.add_argument("--recipes", type=Path, default=REPO_ROOT / "recipes")
    g.add_argument("--corpora", type=Path, default=DEFAULT_CORPORA_DIR)
    g.set_defaults(fn=cmd_gate)

    c = sub.add_parser("conformance", help="run frozen vectors against an IMF zip")
    c.add_argument("--vectors", required=True, type=Path)
    c.add_argument("--zip", required=True, type=Path)
    c.set_defaults(fn=cmd_conformance)

    h = sub.add_parser("housekeeper",
                       help="bucket inventory + prune plan (dry-run only)")
    h.add_argument("--bucket", default="buckets/Interscript/isx-training")
    h.add_argument("--prefix", default="run-")
    h.set_defaults(fn=cmd_housekeeper)

    args = ap.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
