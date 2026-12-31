"""WO52 M2 gates — hardened by WO51, registried by WO55.

Gates are REGISTERED objects: `evaluate()` runs every registered gate
and adding a gate (conformance, regression, a future claims gate) is a
registration, never an edit to this module. Each gate receives a
GateContext; missing inputs fail the gate loudly — silence is never
success.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar

import yaml

from pipeline.contracts import (
    ParityGate as ParityGateSpec,
)
from pipeline.contracts import (
    RecipeSpec,
    _license_blocked_source,
    load_corpus,
)


@dataclass
class GateResult:
    name: str
    passed: bool
    detail: str


@dataclass
class GateContext:
    metrics: dict | None = None
    parity: dict | None = None
    corpora_dir: Path | None = None
    conformance_path: Path | None = None
    registry: dict | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class BaseGate:
    name: ClassVar[str] = "gate"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        raise NotImplementedError


_REGISTRY: dict[str, BaseGate] = {}


def register_gate(gate: BaseGate) -> None:
    _REGISTRY[gate.name] = gate


def registered_gates() -> list[str]:
    return sorted(_REGISTRY)


# ---- the three proven gates -------------------------------------------------


def check_quality(recipe: RecipeSpec, metrics: dict | None) -> GateResult:
    if metrics is None:
        return GateResult("quality", False, "no metrics provided")
    failures: list[str] = []
    details: list[str] = []
    for key, threshold in recipe.gates.quality.items():
        metric = key.removesuffix("_max")
        value = metrics.get(metric)
        if value is None:
            failures.append(f"metric '{metric}' missing")
        elif value > threshold:
            failures.append(f"{metric} {value} > {key} {threshold}")
        else:
            details.append(f"{metric}={value}<={threshold}")
    if failures:
        return GateResult("quality", False, "; ".join(failures))
    return GateResult("quality", True, ", ".join(details))


def check_parity_classification(
    gate: ParityGateSpec, parity: dict[str, Any]
) -> GateResult:
    """WO92 gate law for classification-style artifacts (the plane
    family): a confident flip in a generation artifact means a different
    generated string, so flips gate — but a per-char classifier is
    expected to flip low-margin characters under quantization (WO92
    ship-gate, heb-wo92-shipgate 600-row slice: 33.8-48.0% of rows
    flipped across int8 arms while the int8-dynamic DER delta stayed
    +0.05pp). The quality-faithful criterion is therefore the DER delta
    vs the fp32 reference on the committed eval slice; generation
    artifacts keep the flip/agreement law untouched."""
    der_ref = parity.get("der_reference_pp")
    der_cand = parity.get("der_candidate_pp")
    delta = parity.get("der_delta_pp")
    samples = parity.get("samples")
    if delta is None:
        if der_ref is None or der_cand is None:
            return GateResult(
                "parity",
                False,
                "classification parity needs der_delta_pp or both "
                "der_reference_pp and der_candidate_pp in the results",
            )
        delta = round(float(der_cand) - float(der_ref), 4)
    if samples is None:
        return GateResult(
            "parity",
            False,
            "classification parity needs the eval-slice sample count",
        )
    if int(samples) < gate.min_samples:
        return GateResult(
            "parity",
            False,
            f"eval slice has {samples} samples < the "
            f"{gate.min_samples}-sample floor",
        )
    shape = (
        f"DER delta {delta}pp vs fp32 reference "
        f"(ref {der_ref}, candidate {der_cand}) on {samples} samples"
    )
    if float(delta) > gate.der_delta_max_pp:
        return GateResult(
            "parity",
            False,
            f"{shape} exceeds the {gate.der_delta_max_pp}pp budget",
        )
    return GateResult(
        "parity",
        True,
        f"classification {shape} <= {gate.der_delta_max_pp}pp budget",
    )


def check_parity(recipe: RecipeSpec, parity: dict | None) -> GateResult:
    if parity is None:
        return GateResult("parity", False, "no parity results provided")
    gate = recipe.gates.parity
    if gate.kind == "classification":
        return check_parity_classification(gate, parity)
    if gate.mode == "single-row":
        cer = parity.get("ort_single_cer")
        if cer is None:
            return GateResult(
                "parity",
                False,
                "mode is single-row but no ort_single_cer in results — "
                "the harness must decode the way the runtime decodes",
            )
        agree = parity.get("single_vs_batched_agree")
        if agree is None or agree < gate.agree_min:
            return GateResult(
                "parity",
                False,
                f"single-row agreement {agree} < {gate.agree_min}",
            )
    detail = f"mode={gate.mode} agree={parity.get('single_vs_batched_agree')}"
    if gate.three_way:
        three = parity.get("agree_bf16_ort")
        if three is None or three < gate.agree_min:
            return GateResult(
                "parity",
                False,
                f"three-way bf16/ORT agreement {three} < {gate.agree_min}",
            )
        detail += f" three_way={three}"
    return GateResult("parity", True, detail)


def check_license(recipe: RecipeSpec, corpora_dir: Path) -> GateResult:
    names = {ref.split("@", 1)[0] for ref in recipe.corpora.values()}
    for name in sorted(names):
        try:
            corpus = load_corpus(Path(corpora_dir) / f"{name}.yaml")
        except Exception as e:  # noqa: BLE001 — restricted/unreadable registry entry
            return GateResult("license", False, f"corpus '{name}': {e}")
        bad = [s for s in corpus.sources if _license_blocked_source(s)]
        if bad:
            ids = ", ".join(f"{s.id}={s.license}" for s in bad)
            return GateResult(
                "license",
                False,
                f"corpus '{name}': restricted or unread license ({ids}) — "
                "owner review required before publishing",
            )
    return GateResult("license", True, f"corpora {sorted(names)} licensed")


# ---- gate adapters (registry form of the functions above) -------------------


class QualityGate(BaseGate):
    name = "quality"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        return check_quality(recipe, ctx.metrics)


class ParityGate(BaseGate):
    name = "parity"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        return check_parity(recipe, ctx.parity)


class LicenseGate(BaseGate):
    name = "license"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        return check_license(recipe, ctx.corpora_dir)


# ---- WO55 gates (exist because the registry makes them cheap) ---------------


class ConformanceGate(BaseGate):
    """The frozen-fixture gate: a model ships conformance vectors or it
    does not pass. Validated against the vectors schema; byte-exact
    execution stays with `isxml conformance` (needs the artifact)."""

    name = "conformance"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        from pipeline.conformance import validate_vectors

        if ctx.conformance_path is None:
            return GateResult(
                "conformance",
                False,
                "no conformance vectors file — a model ships frozen "
                "fixtures or not at all",
            )
        path = Path(ctx.conformance_path)
        if not path.is_file():
            return GateResult("conformance", False,
                              f"vectors file missing: {path}")
        import json

        vectors = json.loads(path.read_text(encoding="utf-8"))
        problems = validate_vectors(vectors)
        if problems:
            return GateResult("conformance", False, "; ".join(problems))
        return GateResult(
            "conformance",
            True,
            f"{len(vectors['vectors'])} vectors, "
            f"{vectors['decode']['mode']}",
        )


class RegressionGate(BaseGate):
    """Flag-only comparison against the registry's best-known numbers:
    a candidate worse than the shipped line never blocks silently — it
    flags for the owner to waive (spec L2)."""

    name = "regression"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        if not ctx.registry or recipe.id not in ctx.registry:
            return GateResult("regression", True,
                              "no registry baseline for this recipe")
        entry = ctx.registry[recipe.id]
        best = (entry.get("best") or {}) if isinstance(entry, dict) else {}
        flags: list[str] = []
        improves: list[str] = []
        for key in recipe.gates.quality:
            metric = key.removesuffix("_max")
            known = (best.get(metric))
            value = (ctx.metrics or {}).get(metric)
            if known is None or value is None:
                continue
            if value > known:
                flags.append(f"{metric} {value} > best-known {known}")
            elif value < known:
                improves.append(f"{metric} {value} < best-known {known}")
        if flags:
            return GateResult("regression", True,
                              "FLAG (owner waives): " + "; ".join(flags))
        if improves:
            return GateResult("regression", True, "improves: "
                              + "; ".join(improves))
        return GateResult("regression", True, "at parity with registry")


def _numeric_metrics(values: Any) -> dict[str, float]:
    if not isinstance(values, dict):
        return {}
    return {
        str(name): value
        for name, value in values.items()
        if isinstance(value, (int, float)) and not isinstance(value, bool)
    }


def _entry_best(entry: Any) -> dict[str, float]:
    """Best-known numbers for one registry entry: its explicit `best`
    block when declared, else its `metrics:` list rendered as
    {name: value} (models.yaml shape)."""
    if not isinstance(entry, dict):
        return {}
    if isinstance(entry.get("best"), dict):
        return _numeric_metrics(entry["best"])
    best: dict[str, float] = {}
    for metric in entry.get("metrics") or []:
        if not isinstance(metric, dict):
            continue
        name = metric.get("name")
        value = metric.get("value")
        if name is not None and isinstance(value, (int, float)) and not isinstance(
            value, bool
        ):
            best[str(name)] = value
    return best


def load_registry_baseline(path: Path) -> dict[str, dict[str, dict[str, float]]]:
    """Load the regression gate's baseline map from a registry source.

    Two document shapes are accepted (YAML or JSON):

    - a baseline map keyed by recipe id, either in the gate's native
      shape (`{<recipe-id>: {"best": {<metric>: <value>}}}`) or as a
      flat `{<recipe-id>: {<metric>: <value>}}` mapping;
    - a models.yaml-style index (top-level `models:`): each entry's
      best-known numbers are its explicit `best` block when declared,
      else its `metrics:` list rendered as `{name: value}`. The entry is
      keyed by its model id, and by its `recipe` field when the entry
      declares the recipe it trains.

    Numbers are compared as recorded: the metrics JSON handed to the gate
    must use the same metric names and convention as the baseline entry.
    """
    body = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    if not isinstance(body, dict):
        raise ValueError(f"registry {path}: expected a YAML mapping")
    if "models" in body:
        models = body["models"]
        if not isinstance(models, dict):
            raise ValueError(f"registry {path}: 'models' must be a mapping")
        out: dict[str, dict[str, dict[str, float]]] = {}
        for model_id, entry in models.items():
            best = _entry_best(entry)
            out[str(model_id)] = {"best": best}
            if isinstance(entry, dict) and entry.get("recipe"):
                out[str(entry["recipe"])] = {"best": best}
        return out
    out = {}
    for recipe_id, entry in body.items():
        if not isinstance(entry, dict):
            raise ValueError(
                f"registry {path}: entry '{recipe_id}' must be a mapping"
            )
        if "best" in entry:
            out[str(recipe_id)] = {"best": _numeric_metrics(entry.get("best"))}
        else:
            out[str(recipe_id)] = {"best": _numeric_metrics(entry)}
    return out


class BudgetGate(BaseGate):
    """C3: declared performance budgets vs actual index values.

    The index entry may declare perf budgets (size_mb today; latency
    budgets ride the fixture decode in CI). A declared budget that the
    actual artifact violates blocks the gate — regressions are release
    failures, not notes."""

    name = "budgets"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        entry = (ctx.extra or {}).get("index_entry") or {}
        perf = entry.get("perf") or {}
        size_mb = perf.get("size_mb")
        if size_mb is None:
            return GateResult(self.name, True, "no perf budgets declared")
        size = entry.get("size")
        if size is None:
            return GateResult(self.name, False,
                              "perf.size_mb declared but index has no size")
        actual_mb = size / 1_000_000
        if actual_mb > float(size_mb):
            return GateResult(self.name, False,
                              f"artifact {actual_mb:.1f} MB exceeds the "
                              f"declared {float(size_mb):.1f} MB budget")
        detail = (f"{actual_mb:.1f} MB within the "
                  f"{float(size_mb):.1f} MB budget")

        budget_ms = perf.get("decode_ms_per_row")
        if budget_ms is not None:
            measured = (ctx.extra or {}).get("measured") or {}
            ms = measured.get("decode_ms_per_row")
            if ms is None:
                return GateResult(
                    self.name, False,
                    "perf.decode_ms_per_row declared but never assumed: "
                    "no measurement supplied — run tools/bench_decode.py "
                    "or the CI decode bench")
            if float(ms) > float(budget_ms):
                return GateResult(
                    self.name, False,
                    f"decode {float(ms):.1f} ms/row exceeds the declared "
                    f"{float(budget_ms):.1f} ms/row budget")
            detail += (f"; decode {float(ms):.1f} ms/row within the "
                       f"{float(budget_ms):.1f} ms/row budget")
        return GateResult(self.name, True, detail)


class GraphIoGate(BaseGate):
    """WO83: no artifact ships fp16 at the graph boundary. Weights may
    stay fp16 (WO79 owner decision); every graph input and output must
    be fp32 (or non-float). Enforced here so the exporter default can
    never silently regress."""

    name = "graph_io"

    def check(self, recipe: RecipeSpec, ctx: GateContext) -> GateResult:
        art = (ctx.extra or {}).get("artifact_path")
        if not art:
            return GateResult(self.name, True,
                              "artifact not provided — IO guard not "
                              "evaluated (enforced at export/publish)")
        path = Path(art)
        if not path.is_file():
            return GateResult(self.name, False,
                              f"artifact missing: {path}")
        import zipfile

        import onnx
        from onnx import TensorProto

        offenders = []
        with zipfile.ZipFile(path) as z:
            for member in z.namelist():
                if not member.endswith(".onnx"):
                    continue
                m = onnx.load_from_string(z.read(member))
                for kind, infos in (("input", m.graph.input),
                                    ("output", m.graph.output)):
                    for t in infos:
                        tt = t.type.tensor_type
                        if tt.elem_type == TensorProto.FLOAT16:
                            offenders.append(f"{member} {kind} {t.name}")
        if offenders:
            return GateResult(
                self.name, False,
                "fp16 at the graph boundary (WO79): "
                + ", ".join(offenders))
        return GateResult(self.name, True, "graph boundary fp32-clean")


register_gate(QualityGate())
register_gate(ParityGate())
register_gate(LicenseGate())
register_gate(ConformanceGate())
register_gate(RegressionGate())
register_gate(BudgetGate())
register_gate(GraphIoGate())


def evaluate(
    recipe: RecipeSpec,
    corpora_dir: Path,
    metrics: dict | None = None,
    parity: dict | None = None,
    conformance_path: Path | None = None,
    registry: dict | None = None,
) -> list[GateResult]:
    ctx = GateContext(
        metrics=metrics,
        parity=parity,
        corpora_dir=corpora_dir,
        conformance_path=conformance_path,
        registry=registry,
    )
    return [gate.check(recipe, ctx) for gate in _REGISTRY.values()]
