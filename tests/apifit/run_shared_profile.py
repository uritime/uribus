"""Fail-closed runner for the shared offline URI Bus + ApiFit test profile.

This helper accepts explicit runtime paths (via CLI flags or environment
variables) so the repository contains no machine-local paths and default CI
without the private ApiFit wheel continues to pass cleanly.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import re
import subprocess
import sys
import tomllib
from pathlib import Path
from typing import Any, Callable, Mapping, Sequence

SCHEMA = "uritime.uribus.shared-apifit-profile/v1"
REQUIRED_MODULES = (
    "uribus",
    "urtlog",
    "apifit",
    "apifit.engine",
    "apifit.mapping",
    "jsonschema",
)
PROBE_DISTS = (
    "uribus",
    "uritime-urtlog",
    "apifit",
    "jsonschema",
    "rfc3339-validator",
)
DEFAULT_TARGETS = (
    "tests/test_query_api.py",
    "tests/test_interface_parity.py",
)

_COUNT_PATTERNS = {
    "passed": re.compile(r"\b(\d+)\s+passed\b"),
    "failed": re.compile(r"\b(\d+)\s+failed\b"),
    "errors": re.compile(r"\b(\d+)\s+errors?\b"),
    "skipped": re.compile(r"\b(\d+)\s+skipped\b"),
    "xfailed": re.compile(r"\b(\d+)\s+xfailed\b"),
    "xpassed": re.compile(r"\b(\d+)\s+xpassed\b"),
    "subtests_passed": re.compile(r"\b(\d+)\s+subtests?\s+passed\b"),
}


def resolve_extra_paths(
    apifit_src: str | None = None,
    extra_site: Sequence[str] = (),
    env: Mapping[str, str] | None = None,
) -> list[str]:
    """Resolve and validate explicit extra PYTHONPATH directories."""
    source_env = os.environ if env is None else env
    candidates: list[str] = []

    if apifit_src:
        candidates.append(apifit_src)
    else:
        env_src = source_env.get("URIBUS_APIFIT_SRC", "").strip()
        if env_src:
            candidates.append(env_src)

    if extra_site:
        candidates.extend(extra_site)
    else:
        env_site = source_env.get("URIBUS_APIFIT_SITE_PACKAGES", "").strip()
        if env_site:
            candidates.extend(part for part in env_site.split(os.pathsep) if part)

    resolved: list[str] = []
    seen: set[str] = set()
    for raw in candidates:
        path = Path(raw).expanduser()
        if not path.is_dir():
            raise ValueError(f"Configured extra path does not exist or is not a directory: {raw}")
        norm = str(path.resolve())
        if norm not in seen:
            seen.add(norm)
            resolved.append(norm)
    return resolved


def build_pythonpath(
    repo_root: Path,
    extra_paths: Sequence[str],
    existing: str | None = None,
) -> str:
    """Build a deduplicated PYTHONPATH starting with repo src/ and extra paths."""
    parts: list[str] = [str((repo_root / "src").resolve()), *extra_paths]
    if existing:
        parts.extend(entry for entry in existing.split(os.pathsep) if entry)

    deduped: list[str] = []
    seen: set[str] = set()
    for part in parts:
        if part not in seen:
            seen.add(part)
            deduped.append(part)
    return os.pathsep.join(deduped)


def probe_shared_profile(
    required_modules: Sequence[str] = REQUIRED_MODULES,
    importer: Callable[[str], Any] = importlib.import_module,
) -> dict[str, Any]:
    """Check whether every required module can be imported."""
    available: list[str] = []
    missing: list[str] = []
    for module_name in required_modules:
        try:
            importer(module_name)
        except ModuleNotFoundError:
            missing.append(module_name)
        else:
            available.append(module_name)
    return {
        "schema": SCHEMA,
        "ready": len(missing) == 0,
        "required_modules": list(required_modules),
        "available_modules": available,
        "missing_modules": missing,
        "execution_authority": False,
        "acceptance_granted": False,
    }


def parse_pytest_summary(output: str) -> dict[str, int]:
    """Extract pytest summary counts from the final non-empty summary lines."""
    counts = {key: 0 for key in _COUNT_PATTERNS}
    lines = [line.strip() for line in output.splitlines() if line.strip()]
    summary_line = ""
    for line in reversed(lines):
        if any(pattern.search(line) for pattern in _COUNT_PATTERNS.values()):
            summary_line = line
            break
    if not summary_line:
        return counts
    for key, pattern in _COUNT_PATTERNS.items():
        match = pattern.search(summary_line)
        if match:
            counts[key] = int(match.group(1))
    return counts


def verify_zero_skip_summary(counts: Mapping[str, int], exit_code: int) -> dict[str, Any]:
    """Enforce zero skipped, failed, or errored tests in the shared profile."""
    normalized = {key: int(counts.get(key, 0)) for key in _COUNT_PATTERNS}
    reasons: list[str] = []
    if exit_code != 0:
        reasons.append(f"pytest_exit_code_{exit_code}")
    if normalized["passed"] <= 0:
        reasons.append("no_tests_passed")
    if normalized["failed"] > 0:
        reasons.append("failed_tests_present")
    if normalized["errors"] > 0:
        reasons.append("error_tests_present")
    if normalized["skipped"] > 0:
        reasons.append("skipped_tests_forbidden_in_shared_profile")
    return {
        "ok": len(reasons) == 0,
        "reasons": reasons,
        "counts": normalized,
    }


def read_pyproject_version(repo_root: Path) -> str | None:
    """Read `[project].version` from `pyproject.toml`, or return None if unavailable."""
    pyproject = repo_root / "pyproject.toml"
    if not pyproject.is_file():
        return None
    try:
        data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError):
        return None
    version = data.get("project", {}).get("version")
    return version if isinstance(version, str) and version else None


def classify_module_origin(
    module_file: str | None,
    repo_root: Path,
    extra_paths: Sequence[str] = (),
) -> str:
    """Classify where a module was imported from without embedding host paths."""
    if not module_file:
        return "missing"
    resolved_mod = Path(module_file).resolve()
    repo_src = (repo_root / "src").resolve()
    if resolved_mod.is_relative_to(repo_src):
        return "repo-src"
    for extra in extra_paths:
        extra_dir = Path(extra).resolve()
        if resolved_mod.is_relative_to(extra_dir):
            return "extra-path"
    return "venv-or-system"


def _enrich_probe_provenance(
    probe: Mapping[str, Any],
    repo_root: Path,
    extra_paths: Sequence[str] = (),
) -> dict[str, Any]:
    """Attach source version, origin classes, and query_api profile metadata."""
    versions = dict(probe.get("versions", {}))
    source_version = probe.get("source_version")
    if source_version is None:
        source_version = read_pyproject_version(repo_root)
    uribus_dist = versions.get("uribus")
    if "dist_version_matches_source" in probe:
        dist_matches = probe["dist_version_matches_source"]
    elif source_version is not None and uribus_dist is not None:
        dist_matches = uribus_dist == source_version
    else:
        dist_matches = None

    module_paths = dict(probe.get("module_paths", {}))
    if "module_origins" in probe:
        module_origins = dict(probe["module_origins"])
    elif module_paths:
        module_origins = {
            mod: classify_module_origin(module_paths.get(mod), repo_root, extra_paths)
            for mod in REQUIRED_MODULES
        }
    else:
        module_origins = {}

    return {
        "source_version": source_version,
        "dist_version_matches_source": dist_matches,
        "module_paths": module_paths,
        "module_origins": module_origins,
        "dist_paths": dict(probe.get("dist_paths", {})),
        "query_api_profile": probe.get("query_api_profile"),
    }


def _repo_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _run_subprocess_probe(env: Mapping[str, str], cwd: Path) -> dict[str, Any]:
    code = (
        "import importlib, json\n"
        "from importlib import metadata\n"
        f"mods = {list(REQUIRED_MODULES)!r}\n"
        f"dists = {list(PROBE_DISTS)!r}\n"
        "avail, miss, mod_paths = [], [], {}\n"
        "for m in mods:\n"
        "    try:\n"
        "        mod = importlib.import_module(m)\n"
        "    except ModuleNotFoundError:\n"
        "        miss.append(m)\n"
        "        mod_paths[m] = None\n"
        "    else:\n"
        "        avail.append(m)\n"
        "        mod_paths[m] = getattr(mod, '__file__', None)\n"
        "versions, dist_paths = {}, {}\n"
        "for dist in dists:\n"
        "    try:\n"
        "        d = metadata.distribution(dist)\n"
        "    except metadata.PackageNotFoundError:\n"
        "        versions[dist] = None\n"
        "        dist_paths[dist] = None\n"
        "    else:\n"
        "        versions[dist] = d.version\n"
        "        dist_paths[dist] = str(d._path) if getattr(d, '_path', None) is not None else None\n"
        "query_api_profile = None\n"
        "try:\n"
        "    from uribus.query_api import apifit_profile_status\n"
        "    query_api_profile = apifit_profile_status()\n"
        "except Exception:\n"
        "    query_api_profile = None\n"
        f"print(json.dumps({{'schema': {SCHEMA!r}, 'ready': len(miss)==0, "
        "'required_modules': mods, 'available_modules': avail, 'missing_modules': miss, "
        "'module_paths': mod_paths, 'versions': versions, 'dist_paths': dist_paths, "
        "'query_api_profile': query_api_profile, "
        "'execution_authority': False, 'acceptance_granted': False}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(cwd),
        env=dict(env),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        raise RuntimeError(f"Probe subprocess failed ({proc.returncode}): {proc.stderr.strip()}")
    return json.loads(proc.stdout.strip())


def _run_parity_surface_probe(env: Mapping[str, str], cwd: Path) -> bool:
    code = (
        "import json, tempfile\n"
        "from pathlib import Path\n"
        "from uribus.interface_parity import check_query_parity\n"
        "from uribus.records import URIBUS_RECORD_SCHEMA, write_jsonl\n"
        "with tempfile.TemporaryDirectory() as tmp:\n"
        "    p = Path(tmp) / 'sample.uribus.jsonl'\n"
        "    write_jsonl(p, [{'schema': URIBUS_RECORD_SCHEMA, 'event_id': 'e1', 'kind': 'log', "
        "'source': 'probe', 'urt': {'at_us': 1}, 'status': 'ok'}], append=False)\n"
        "    res = check_query_parity([p], 'select event_id from records order by event_id')\n"
        "    print(json.dumps({'ok': res['ok'], 'apifit_available': res['surfaces']['apifit']['available']}))\n"
    )
    proc = subprocess.run(
        [sys.executable, "-c", code],
        cwd=str(cwd),
        env=dict(env),
        capture_output=True,
        text=True,
        check=False,
    )
    if proc.returncode != 0:
        return False
    payload = json.loads(proc.stdout.strip())
    return bool(payload.get("ok") and payload.get("apifit_available"))


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Run the URI Bus + ApiFit shared offline verification profile (fail-closed, zero skips)."
    )
    parser.add_argument("--apifit-src", default=None, help="Path to ApiFit source directory (e.g. proto/).")
    parser.add_argument(
        "--extra-site",
        action="append",
        default=[],
        help="Additional site-packages directory supplying optional dependencies (repeatable).",
    )
    parser.add_argument("--full", action="store_true", help="Run the full tests/ suite instead of default targets.")
    parser.add_argument("--probe-only", action="store_true", help="Only probe required imports and emit JSON.")
    parser.add_argument("--json-out", default=None, help="Optional path to write the JSON report.")
    parser.add_argument(
        "--disable-governance-plugin",
        action="store_true",
        help="Pass -p no:wellmanifest_governance to pytest for standalone read-only probes.",
    )
    return parser


def _emit_report(report: Mapping[str, Any], json_out: str | None) -> None:
    text = json.dumps(report, indent=2, sort_keys=True)
    if json_out:
        out_path = Path(json_out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(text + "\n", encoding="utf-8")
    print(text)


def main(argv: Sequence[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    repo_root = _repo_root()
    try:
        extra_paths = resolve_extra_paths(apifit_src=args.apifit_src, extra_site=args.extra_site)
    except ValueError as exc:
        _emit_report(
            {
                "schema": SCHEMA,
                "ready": False,
                "zero_skip_ok": False,
                "error": str(exc),
                "executionAuthority": False,
                "acceptanceGranted": False,
            },
            args.json_out,
        )
        return 2

    env = dict(os.environ)
    env["PYTHONPATH"] = build_pythonpath(repo_root, extra_paths, existing=env.get("PYTHONPATH"))
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    probe = _run_subprocess_probe(env, repo_root)
    provenance = _enrich_probe_provenance(probe, repo_root, extra_paths)
    if args.probe_only or not probe["ready"]:
        report = {
            "schema": SCHEMA,
            "ready": bool(probe["ready"]),
            "missing_modules": probe["missing_modules"],
            "available_modules": probe["available_modules"],
            "versions": probe.get("versions", {}),
            "source_version": provenance["source_version"],
            "dist_version_matches_source": provenance["dist_version_matches_source"],
            "module_paths": provenance["module_paths"],
            "module_origins": provenance["module_origins"],
            "dist_paths": provenance["dist_paths"],
            "query_api_profile": provenance["query_api_profile"],
            "zero_skip_ok": None if args.probe_only else False,
            "executionAuthority": False,
            "acceptanceGranted": False,
        }
        _emit_report(report, args.json_out)
        return 0 if (args.probe_only and probe["ready"]) else 2

    targets = ["tests"] if args.full else list(DEFAULT_TARGETS)
    cmd = [sys.executable, "-m", "pytest", "-q", "-ra", "-p", "no:cacheprovider"]
    if args.disable_governance_plugin:
        cmd.extend(["-p", "no:wellmanifest_governance"])
    cmd.extend(targets)

    proc = subprocess.run(
        cmd,
        cwd=str(repo_root),
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    combined_output = f"{proc.stdout}\n{proc.stderr}"
    counts = parse_pytest_summary(combined_output)
    gate = verify_zero_skip_summary(counts, proc.returncode)
    apifit_surface_available = _run_parity_surface_probe(env, repo_root)

    reasons = list(gate["reasons"])
    if not apifit_surface_available:
        reasons.append("apifit_parity_surface_unavailable")

    ok = gate["ok"] and apifit_surface_available
    report = {
        "schema": SCHEMA,
        "ready": True,
        "zero_skip_ok": ok,
        "reasons": reasons,
        "counts": gate["counts"],
        "pytest_exit_code": proc.returncode,
        "apifit_surface_available": apifit_surface_available,
        "targets": targets,
        "versions": probe.get("versions", {}),
        "source_version": provenance["source_version"],
        "dist_version_matches_source": provenance["dist_version_matches_source"],
        "module_paths": provenance["module_paths"],
        "module_origins": provenance["module_origins"],
        "dist_paths": provenance["dist_paths"],
        "query_api_profile": provenance["query_api_profile"],
        "executionAuthority": False,
        "acceptanceGranted": False,
    }
    _emit_report(report, args.json_out)
    return 0 if ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
