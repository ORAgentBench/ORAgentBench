#!/usr/bin/env python3
"""Collect compact, reproducible evidence around a PySCIPOpt solve.

Import ``solve_with_evidence`` from solver code, or run this file with
``--demo`` to verify the instrumentation in a PySCIPOpt environment.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import traceback
from collections import Counter
from pathlib import Path
from typing import Any


AUTO_CONS = re.compile(r"^c\d+$")
AUTO_VAR = re.compile(r"^x\d+$")
INFEASIBLE_STATUSES = {"infeasible"}
AMBIGUOUS_STATUSES = {"inforunbd", "infeasibleorunbounded"}
NO_FINAL_INCUMBENT_STATUSES = (
    INFEASIBLE_STATUSES | AMBIGUOUS_STATUSES | {"unbounded"}
)
SCIP_INFINITY_CUTOFF = 9e19
GENERATED_FILENAMES = (
    "best.sol",
    "diagnostics.json",
    "iis.cip",
    "model.cip",
    "parameters.set",
    "scip.log",
    "scip_statistics.json",
    "scip_statistics.txt",
)


def _json_ready(value: Any, depth: int = 0) -> Any:
    if depth >= 20:
        return repr(value)
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, Path):
        return str(value)
    if isinstance(value, dict):
        return {
            str(key): _json_ready(item, depth + 1)
            for key, item in value.items()
        }
    if isinstance(value, (list, tuple)):
        return [_json_ready(item, depth + 1) for item in value]
    if isinstance(value, (set, frozenset)):
        return [
            _json_ready(item, depth + 1)
            for item in sorted(value, key=repr)
        ]
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    item_method = getattr(value, "item", None)
    if callable(item_method):
        try:
            return _json_ready(item_method(), depth + 1)
        except Exception:
            pass
    return repr(value)


def _json_text(value: Any) -> str:
    return json.dumps(
        _json_ready(value),
        allow_nan=False,
        indent=2,
        sort_keys=True,
    )


def _write_json(path: Path, value: Any) -> None:
    path.write_text(_json_text(value), encoding="utf-8")


def _scip_bound(value: Any) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or abs(number) >= SCIP_INFINITY_CUTOFF:
        return None
    return number


def _safe_call(obj: Any, method: str, *args: Any, default: Any = None) -> Any:
    try:
        return _json_ready(getattr(obj, method)(*args))
    except Exception:
        return default


def _artifact_error(
    summary: dict[str, Any], artifact: str, exc: Exception
) -> None:
    summary.setdefault("artifact_errors", []).append(
        {
            "artifact": artifact,
            "error": f"{type(exc).__name__}: {exc}",
        }
    )


def _clean_known_artifacts(
    destination: Path, summary: dict[str, Any]
) -> None:
    removed = []
    for filename in GENERATED_FILENAMES:
        path = destination / filename
        if path.is_file() or path.is_symlink():
            try:
                path.unlink()
                removed.append(filename)
            except OSError as exc:
                _artifact_error(summary, f"stale:{filename}", exc)
        elif path.exists():
            summary.setdefault("artifact_errors", []).append(
                {
                    "artifact": f"stale:{filename}",
                    "error": "expected a generated file but found a directory",
                }
            )
    if removed:
        summary["removed_stale_artifacts"] = removed


def _family(name: str) -> str:
    for delimiter in ("[", "(", "{", ":"):
        if delimiter in name:
            return name.split(delimiter, 1)[0]
    return name


def _name_profile(names: list[str], auto_pattern: re.Pattern[str]) -> dict[str, Any]:
    counts = Counter(names)
    duplicates = sorted(name for name, count in counts.items() if count > 1)
    families = Counter(_family(name) for name in names)
    return {
        "family_counts": dict(sorted(families.items())),
        "duplicate_names": duplicates[:100],
        "automatic_name_count": sum(bool(auto_pattern.match(name)) for name in names),
    }


def _positive_range(values: list[float]) -> dict[str, Any]:
    magnitudes = [abs(value) for value in values if value != 0 and math.isfinite(value)]
    if not magnitudes:
        return {"min_abs_nonzero": None, "max_abs": None, "ratio": None}
    minimum = min(magnitudes)
    maximum = max(magnitudes)
    return {
        "min_abs_nonzero": minimum,
        "max_abs": maximum,
        "ratio": maximum / minimum,
    }


def _model_profile(model: Any) -> dict[str, Any]:
    variables = list(model.getVars(transformed=False))
    constraints = list(model.getConss(transformed=False))
    variable_names = [variable.name for variable in variables]
    constraint_names = [constraint.name for constraint in constraints]

    objective = []
    finite_bounds = []
    for variable in variables:
        objective.append(float(variable.getObj()))
        for bound in (variable.getLbOriginal(), variable.getUbOriginal()):
            if math.isfinite(bound) and abs(bound) < 1e19:
                finite_bounds.append(float(bound))

    coefficients: list[float] = []
    sides: list[float] = []
    linear_rows = 0
    nonprofiled_rows = 0
    for constraint in constraints:
        try:
            values = model.getConsVals(constraint)
            coefficients.extend(float(value) for value in values)
            for side in (model.getLhs(constraint), model.getRhs(constraint)):
                if math.isfinite(side) and abs(side) < 1e19:
                    sides.append(float(side))
            linear_rows += 1
        except Exception:
            nonprofiled_rows += 1

    return {
        "stage": _safe_call(model, "getStageName"),
        "objective_sense": _safe_call(model, "getObjectiveSense"),
        "variables": {
            "total": len(variables),
            "binary": sum(variable.vtype() == "BINARY" for variable in variables),
            "integer": sum(variable.vtype() in {"INTEGER", "IMPLINT"} for variable in variables),
            "continuous": sum(variable.vtype() == "CONTINUOUS" for variable in variables),
            **_name_profile(variable_names, AUTO_VAR),
        },
        "constraints": {
            "total": len(constraints),
            "linear_profiled": linear_rows,
            "not_linear_profiled": nonprofiled_rows,
            **_name_profile(constraint_names, AUTO_CONS),
        },
        "numeric_ranges": {
            "objective": _positive_range(objective),
            "linear_coefficients": _positive_range(coefficients),
            "finite_bounds": _positive_range(finite_bounds),
            "finite_sides": _positive_range(sides),
        },
    }


def _extract_native_metrics(path: Path) -> dict[str, Any]:
    try:
        native = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": f"could not parse SCIP statistics JSON: {exc}"}

    timing = native.get("timing", {})
    original = native.get("origprob", {})
    presolved = native.get("presolvedprob", {})
    solution = native.get("solution", {})
    root = native.get("root", {})
    tree = native.get("tree", {})
    result = {
        "timing": {
            key: timing.get(key)
            for key in ("total_time", "solving_time", "presolving_time", "reading_time")
        },
        "original_problem": {
            key: original.get(key)
            for key in (
                "num_variables",
                "num_binary_variables",
                "num_integer_variables",
                "num_continuous_variables",
                "num_initial_constraints",
            )
        },
        "presolved_problem": {
            key: presolved.get(key)
            for key in (
                "num_variables",
                "num_binary_variables",
                "num_integer_variables",
                "num_continuous_variables",
                "num_initial_constraints",
                "constraint_nonzeros",
            )
        },
        "solution": {
            key: solution.get(key)
            for key in (
                "solutions_found",
                "improvements",
                "primal_bound",
                "dual_bound",
                "gap",
                "first_primal_bound",
                "first_solution_time",
                "first_solution_nodes",
            )
        },
        "root": {
            key: root.get(key)
            for key in (
                "first_lp_value",
                "first_lp_iterations",
                "first_lp_time",
                "final_dual_bound",
                "final_root_iterations",
            )
        },
        "tree": tree.get("nodes", {}),
    }
    for section in ("solution", "root"):
        for key, value in result[section].items():
            if (
                isinstance(value, (int, float))
                and abs(value) >= SCIP_INFINITY_CUTOFF
            ):
                result[section][key] = None
    if result["solution"].get("first_solution_nodes") == -1:
        result["solution"]["first_solution_nodes"] = None
    return result


def _iis_profile(model: Any, artifact_dir: Path) -> dict[str, Any]:
    try:
        iis = model.generateIIS()
        subproblem = iis.getSubscip()
        constraint_names = [constraint.name for constraint in subproblem.getConss()]
        variable_names = [variable.name for variable in subproblem.getVars()]
        iis_path = artifact_dir / "iis.cip"
        subproblem.writeProblem(str(iis_path), verbose=False)
        return {
            "irreducible": bool(iis.isSubscipIrreducible()),
            "infeasible": bool(iis.isSubscipInfeasible()),
            "generation_time": iis.getTime(),
            "generation_nodes": iis.getNNodes(),
            "constraint_count": len(constraint_names),
            "variable_count": len(variable_names),
            "constraint_families": dict(
                sorted(Counter(_family(name) for name in constraint_names).items())
            ),
            "variable_families": dict(
                sorted(Counter(_family(name) for name in variable_names).items())
            ),
            "constraint_names": constraint_names[:500],
            "variable_names": variable_names[:500],
            "truncated": len(constraint_names) > 500 or len(variable_names) > 500,
            "problem_file": str(iis_path),
        }
    except Exception as exc:
        return {
            "error": f"{type(exc).__name__}: {exc}",
            "note": "IIS generation is evidence collection, not a repair.",
        }


def _solve_profile(model: Any) -> dict[str, Any]:
    number_of_solutions = _safe_call(model, "getNSols", default=0)
    status = str(_safe_call(model, "getStatus", default="unknown"))
    normalized_status = status.lower().replace(" ", "")
    incumbent_available = (
        bool(number_of_solutions)
        and normalized_status not in NO_FINAL_INCUMBENT_STATUSES
    )
    profile = {
        "stage": _safe_call(model, "getStageName"),
        "status": status,
        "solutions": number_of_solutions,
        "solutions_found": _safe_call(model, "getNSolsFound"),
        "incumbent_available": incumbent_available,
        "solving_time": _safe_call(model, "getSolvingTime"),
        "presolving_time": _safe_call(model, "getPresolvingTime"),
        "nodes": _safe_call(model, "getNNodes"),
        "lp_iterations": _safe_call(model, "getNLPIterations"),
        "original_variables": _safe_call(model, "getNVars", False),
        "transformed_variables": _safe_call(model, "getNVars", True),
        "original_constraints": _safe_call(model, "getNConss", False),
        "transformed_constraints": _safe_call(model, "getNConss", True),
    }
    if incumbent_available:
        profile.update(
            {
                "objective": _scip_bound(_safe_call(model, "getObjVal")),
                "primal_bound": _scip_bound(_safe_call(model, "getPrimalbound")),
                "dual_bound": _scip_bound(_safe_call(model, "getDualbound")),
                "gap": _scip_bound(_safe_call(model, "getGap")),
            }
        )
    else:
        profile.update(
            {
                "objective": None,
                "primal_bound": _scip_bound(_safe_call(model, "getPrimalbound")),
                "dual_bound": _scip_bound(_safe_call(model, "getDualbound")),
                "gap": None,
            }
        )
    return profile


def solve_with_evidence(
    model: Any,
    artifact_dir: str | Path,
    *,
    context: dict[str, Any] | None = None,
    time_limit: float | None = None,
    gap_limit: float | None = None,
    node_limit: int | None = None,
    generate_iis: bool = True,
    write_native_statistics: bool = True,
    write_problem: bool = True,
    clean_known_artifacts: bool = True,
    reraise: bool = True,
) -> dict[str, Any]:
    """Optimize a PySCIPOpt model and persist evidence around the run."""

    destination = Path(artifact_dir)
    destination.mkdir(parents=True, exist_ok=True)
    summary: dict[str, Any] = {
        "schema_version": 2,
        "context": _json_ready(context or {}),
        "artifacts": {},
    }
    diagnostics_path = destination / "diagnostics.json"
    if clean_known_artifacts:
        _clean_known_artifacts(destination, summary)

    try:
        if time_limit is not None:
            model.setParam("limits/time", float(time_limit))
        if gap_limit is not None:
            model.setParam("limits/gap", float(gap_limit))
        if node_limit is not None:
            model.setParam("limits/nodes", int(node_limit))
    except Exception as exc:
        summary["runtime_error"] = {
            "phase": "solver_configuration",
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        summary["artifacts"]["diagnostics"] = str(diagnostics_path)
        _write_json(diagnostics_path, summary)
        if reraise:
            raise
        return summary

    try:
        summary["model"] = _model_profile(model)
    except Exception as exc:
        summary["model_profile_error"] = f"{type(exc).__name__}: {exc}"
    log_path = destination / "scip.log"
    try:
        model.setLogfile(str(log_path))
        summary["artifacts"]["log"] = str(log_path)
    except Exception as exc:
        _artifact_error(summary, "log", exc)

    if write_problem:
        problem_path = destination / "model.cip"
        try:
            model.writeProblem(str(problem_path), verbose=False)
            summary["artifacts"]["problem"] = str(problem_path)
        except Exception as exc:
            _artifact_error(summary, "problem", exc)

    parameter_path = destination / "parameters.set"
    try:
        model.writeParams(
            str(parameter_path), comments=True, onlychanged=True, verbose=False
        )
        summary["artifacts"]["parameters"] = str(parameter_path)
    except Exception as exc:
        _artifact_error(summary, "parameters", exc)

    try:
        model.optimize()
    except Exception as exc:
        summary["runtime_error"] = {
            "type": type(exc).__name__,
            "message": str(exc),
            "traceback": traceback.format_exc(),
        }
        summary["runtime_error"]["phase"] = "optimize"
        summary["artifacts"]["diagnostics"] = str(diagnostics_path)
        _write_json(diagnostics_path, summary)
        if reraise:
            raise
        return summary

    summary["solve"] = _solve_profile(model)
    status = summary["solve"]["status"].lower().replace(" ", "")
    if summary["solve"]["incumbent_available"]:
        solution_path = destination / "best.sol"
        try:
            model.writeBestSol(str(solution_path), write_zeros=False)
            summary["artifacts"]["best_solution"] = str(solution_path)
        except Exception as exc:
            _artifact_error(summary, "best_solution", exc)

    if write_native_statistics:
        statistics_json = destination / "scip_statistics.json"
        statistics_text = destination / "scip_statistics.txt"
        try:
            model.writeStatisticsJson(str(statistics_json))
            summary["artifacts"]["statistics_json"] = str(statistics_json)
            summary["native_metrics"] = _extract_native_metrics(statistics_json)
            if not summary["solve"]["incumbent_available"]:
                summary["native_metrics"].get("solution", {})["gap"] = None
        except Exception as exc:
            _artifact_error(summary, "statistics_json", exc)
        try:
            model.writeStatistics(str(statistics_text))
            summary["artifacts"]["statistics_text"] = str(statistics_text)
        except Exception as exc:
            _artifact_error(summary, "statistics_text", exc)

    if generate_iis and status in INFEASIBLE_STATUSES:
        summary["iis"] = _iis_profile(model, destination)

    summary["artifacts"]["diagnostics"] = str(diagnostics_path)
    _write_json(diagnostics_path, summary)
    return summary


def _demo_model(kind: str) -> Any:
    from pyscipopt import Model

    model = Model(f"diagnostic_{kind}")
    if kind == "infeasible":
        x = model.addVar(lb=0.0, name="flow[item_a]")
        model.addCons(x >= 5.0, name="demand[item_a]")
        model.addCons(x <= 3.0, name="capacity[item_a]")
        model.setObjective(x, "minimize")
    elif kind == "unbounded":
        x = model.addVar(lb=0.0, ub=None, name="sales[item_a]")
        model.setObjective(x, "maximize")
    else:
        x = model.addVar(vtype="B", name="select[item_a]")
        model.addCons(x <= 1.0, name="capacity[item_a]")
        model.setObjective(4.0 * x, "maximize")
    return model


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", choices=("optimal", "infeasible", "unbounded"))
    parser.add_argument("--artifact-dir", required=True)
    parser.add_argument("--time-limit", type=float, default=5.0)
    args = parser.parse_args()
    if not args.demo:
        parser.error("--demo is required when running this helper directly")

    summary = solve_with_evidence(
        _demo_model(args.demo),
        args.artifact_dir,
        context={"demo": args.demo},
        time_limit=args.time_limit,
        reraise=False,
    )
    print(_json_text(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
