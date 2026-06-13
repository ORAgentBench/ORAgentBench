#!/usr/bin/env python3
"""Generate evidence-led diagnostic leads from scip_evidence.py output."""

from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from typing import Any


def _number(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _lead(
    priority: int,
    layer: str,
    observation: str,
    interpretation: str,
    test: str,
    repair: str,
) -> dict[str, Any]:
    return {
        "priority": priority,
        "layer": layer,
        "observation": observation,
        "interpretation": interpretation,
        "discriminating_test": test,
        "repair_if_confirmed": repair,
    }


def diagnose(evidence: dict[str, Any]) -> list[dict[str, Any]]:
    leads: list[dict[str, Any]] = []
    artifact_errors = evidence.get("artifact_errors") or []
    if artifact_errors:
        sample = "; ".join(
            f"{item.get('artifact')}: {item.get('error')}"
            for item in artifact_errors[:3]
        )
        leads.append(
            _lead(
                2,
                "evidence collection",
                f"{len(artifact_errors)} diagnostic artifact operation(s) failed: {sample}",
                "The optimization result may still be valid, but the evidence package is incomplete.",
                "Check artifact-directory permissions and whether a generated filename is occupied by a directory; rerun without changing the model.",
                "Repair the evidence path or disable only the unavailable optional artifact.",
            )
        )

    model_profile_error = evidence.get("model_profile_error")
    if model_profile_error:
        leads.append(
            _lead(
                2,
                "evidence collection",
                f"Model profiling failed: {model_profile_error}",
                "The solve may proceed, but size, naming, or numeric-range evidence is unavailable.",
                "Check the PySCIPOpt version and model stage, then profile a minimal model using the same constraint types.",
                "Adapt the profiler for the unsupported model feature without changing the formulation.",
            )
        )

    runtime_error = evidence.get("runtime_error")
    if runtime_error:
        phase = runtime_error.get("phase", "unknown phase")
        leads.append(
            _lead(
                1,
                "execution/API",
                f"Failure during {phase}: {runtime_error.get('type')}: {runtime_error.get('message')}",
                "The solve did not complete, so solver-status conclusions are premature.",
                "Reproduce the same command and inspect the first project frame in the traceback; verify paths, schema, tuple keys, types, and API signatures.",
                "Repair the earliest confirmed runtime or contract mismatch, then rerun unchanged inputs.",
            )
        )
        leads.sort(key=lambda item: item["priority"])
        return leads

    model = evidence.get("model", {})
    variables = model.get("variables", {})
    constraints = model.get("constraints", {})
    numeric = model.get("numeric_ranges", {})
    solve = evidence.get("solve", {})
    native = evidence.get("native_metrics", {})
    native_solution = native.get("solution", {})
    native_root = native.get("root", {})
    status = str(solve.get("status", "unknown")).lower().replace(" ", "")
    solutions = int(solve.get("solutions") or 0)
    incumbent_available = bool(solve.get("incumbent_available"))
    nodes = int(solve.get("nodes") or 0)

    unnamed_constraints = int(constraints.get("automatic_name_count") or 0)
    if unnamed_constraints:
        leads.append(
            _lead(
                2,
                "model construction",
                f"{unnamed_constraints} constraints use automatic names.",
                "IIS, logs, and exported models will be harder to map to business rules.",
                "Name major constraint families with source keys and rerun the same case.",
                "Preserve semantic names such as capacity[resource,period] and balance[item,period].",
            )
        )

    duplicate_constraints = constraints.get("duplicate_names") or []
    if duplicate_constraints:
        leads.append(
            _lead(
                1,
                "model construction",
                f"Duplicate constraint names detected: {duplicate_constraints[:5]}",
                "Construction loops may duplicate rows or make diagnostic mapping ambiguous.",
                "Compare expected and created key counts for the affected families.",
                "Correct the index loop or naming key; do not merely rename truly duplicated rows.",
            )
        )

    coefficient_ratio = _number(
        numeric.get("linear_coefficients", {}).get("ratio")
    )
    if coefficient_ratio is not None and coefficient_ratio >= 1e8:
        leads.append(
            _lead(
                3,
                "numerics",
                f"Linear coefficient magnitude ratio is about {coefficient_ratio:.3g}.",
                "Large scale separation can weaken tolerances, bounds, and LP behavior, but is not proof of numerical failure.",
                "Rescale a diagnostic copy and compare status, violations, root bound, and runtime under the same budget.",
                "Normalize units and tighten derived coefficients or big-M values while preserving semantics.",
            )
        )

    if not solve:
        leads.append(
            _lead(
                1,
                "evidence collection",
                "No solve profile or runtime error is present.",
                "The evidence file is incomplete or incompatible with the expected schema.",
                "Regenerate the evidence from the original run and verify the helper completed writing diagnostics.json.",
                "Repair the evidence-generation path before diagnosing model behavior.",
            )
        )
    elif status == "infeasible":
        iis = evidence.get("iis", {})
        families = iis.get("constraint_families") or {}
        family_text = ", ".join(f"{key}={value}" for key, value in families.items())
        observation = f"SCIP status is {solve.get('status')}."
        if family_text:
            observation += f" IIS families: {family_text}."
        leads.append(
            _lead(
                1,
                "feasibility",
                observation,
                "The implemented model has a conflicting subsystem; the IIS localizes one conflict but does not identify which member is wrong.",
                "Map repeated IIS keys to source rows and equations, then reproduce the conflict on the smallest coherent sub-instance.",
                "Fix model-code drift, contradictory data, or an incorrectly hard rule; add slack only when violation is operationally valid.",
            )
        )
    elif status in {"inforunbd", "infeasibleorunbounded"}:
        leads.append(
            _lead(
                1,
                "mathematical status",
                f"SCIP status is {solve.get('status')}, which does not distinguish infeasibility from unboundedness.",
                "Conflict and improving-direction diagnoses remain competing hypotheses; an IIS is not yet justified.",
                "Use a solver-supported disambiguation run and a zero-objective feasibility copy, then follow the proven infeasible or unbounded branch.",
                "Repair only after the rerun identifies a conflict or an improving unbounded direction.",
            )
        )
    elif status == "unbounded":
        leads.append(
            _lead(
                1,
                "boundedness",
                "SCIP reports the implemented model as unbounded.",
                "At least one improving direction lacks an effective limiting mechanism.",
                "Run a zero-objective feasibility copy and add temporary diagnostic bounds by variable family to identify the improving direction; inspect signs, balances, and activation links.",
                "Add the missing physical/economic bound, conservation rule, or linking constraint rather than retaining arbitrary diagnostic bounds.",
            )
        )
    elif not incumbent_available:
        solving_time = _number(solve.get("solving_time")) or 0.0
        root_time = _number(native_root.get("first_lp_time"))
        if nodes == 0:
            interpretation = (
                "Search did not move beyond presolve/root, so build size, presolve, root LP, "
                "or immediate feasibility propagation is a stronger lead than tree tuning."
            )
        else:
            interpretation = (
                "The tree was explored without a feasible incumbent; feasibility search, "
                "symmetry, weak propagation, or missing start construction are plausible."
            )
        leads.append(
            _lead(
                1,
                "search/feasibility",
                f"No incumbent after {solving_time:.3g}s and {nodes} processed nodes; first root LP time={root_time}.",
                interpretation,
                "Solve a coherent reduced instance, test a validated warm start, and compare a feasibility-only or relaxed model.",
                "Improve feasible-start construction, sparse domains, formulation strength, or decomposition according to the experiment.",
            )
        )
    else:
        gap = _number(solve.get("gap"))
        first_solution_time = _number(native_solution.get("first_solution_time"))
        if gap is not None and gap > 0:
            leads.append(
                _lead(
                    2,
                    "solution quality",
                    f"A feasible solution exists with relative gap {gap:.3g}; first solution time={first_solution_time}.",
                    "Gap alone does not reveal whether the incumbent, the bound, or both are weak.",
                    "Compare incumbent quality to a baseline and inspect root/final bounds under a matched budget.",
                    "Use primal heuristics when the incumbent is weak; strengthen bounds/formulation when proof is weak.",
                )
            )
        else:
            leads.append(
                _lead(
                    4,
                    "semantic validation",
                    f"SCIP returned {solve.get('status')} with {solutions} stored solution(s) and a usable incumbent.",
                    "Solver success establishes feasibility only for the implemented model.",
                    "Recompute constraints and objective from extracted decisions, then reload and validate the serialized artifact.",
                    "Repair extraction, model semantics, or output contract only if the independent check exposes a mismatch.",
                )
            )

    leads.sort(key=lambda item: item["priority"])
    return leads


def markdown_report(evidence_path: Path, evidence: dict[str, Any]) -> str:
    solve = evidence.get("solve", {})
    lines = [
        "# OR Diagnostic Leads",
        "",
        f"- Evidence: `{evidence_path}`",
        f"- Status: `{solve.get('status', 'not available')}`",
        f"- Stored solutions: `{solve.get('solutions', 'not available')}`",
        f"- Usable incumbent: `{solve.get('incumbent_available', 'not available')}`",
        f"- Runtime error: `{'yes' if evidence.get('runtime_error') else 'no'}`",
        "",
        "These are evidence-led hypotheses, not automatic root-cause conclusions.",
        "",
    ]
    for index, item in enumerate(diagnose(evidence), start=1):
        lines.extend(
            [
                f"## {index}. {item['layer']} (priority {item['priority']})",
                "",
                f"**Observation:** {item['observation']}",
                "",
                f"**Interpretation:** {item['interpretation']}",
                "",
                f"**Discriminating test:** {item['discriminating_test']}",
                "",
                f"**Repair if confirmed:** {item['repair_if_confirmed']}",
                "",
            ]
        )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("evidence", type=Path)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    if args.format == "json":
        print(json.dumps(diagnose(evidence), indent=2, sort_keys=True))
    else:
        print(markdown_report(args.evidence, evidence))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
