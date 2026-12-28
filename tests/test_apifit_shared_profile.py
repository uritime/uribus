"""Unit tests for the shared offline URI Bus + ApiFit profile runner."""

from __future__ import annotations

import importlib.util
import os
import sys
import types
from pathlib import Path

import pytest

_RUNNER_PATH = Path(__file__).resolve().parent / "apifit" / "run_shared_profile.py"
_SPEC = importlib.util.spec_from_file_location("run_shared_profile", _RUNNER_PATH)
assert _SPEC is not None and _SPEC.loader is not None
run_shared_profile = importlib.util.module_from_spec(_SPEC)
sys.modules["run_shared_profile"] = run_shared_profile
_SPEC.loader.exec_module(run_shared_profile)


def test_probe_shared_profile_fail_closed_when_modules_missing():
    def fake_importer(name: str):
        if name in ("apifit.engine", "jsonschema"):
            raise ModuleNotFoundError(f"No module named '{name}'", name=name)
        return types.SimpleNamespace(__name__=name)

    report = run_shared_profile.probe_shared_profile(importer=fake_importer)
    assert report["schema"] == run_shared_profile.SCHEMA
    assert report["ready"] is False
    assert report["missing_modules"] == ["apifit.engine", "jsonschema"]
    assert "uribus" in report["available_modules"]
    assert report["execution_authority"] is False
    assert report["acceptance_granted"] is False


def test_probe_shared_profile_ready_when_all_modules_present():
    report = run_shared_profile.probe_shared_profile(
        importer=lambda name: types.SimpleNamespace(__name__=name)
    )
    assert report["ready"] is True
    assert report["missing_modules"] == []
    assert report["available_modules"] == list(run_shared_profile.REQUIRED_MODULES)
    assert report["execution_authority"] is False
    assert report["acceptance_granted"] is False


def test_parse_pytest_summary_extracts_counts():
    full_ok = run_shared_profile.parse_pytest_summary(
        "......\n198 passed, 39 subtests passed in 16.09s\n"
    )
    assert full_ok["passed"] == 198
    assert full_ok["skipped"] == 0
    assert full_ok["failed"] == 0
    assert full_ok["errors"] == 0
    assert full_ok["subtests_passed"] == 39

    with_skips = run_shared_profile.parse_pytest_summary(
        "....s.\n190 passed, 8 skipped, 39 subtests passed in 15.10s\n"
    )
    assert with_skips["passed"] == 190
    assert with_skips["skipped"] == 8
    assert with_skips["subtests_passed"] == 39


@pytest.mark.parametrize(
    ("counts", "exit_code", "expected_ok", "expected_reason"),
    [
        ({"passed": 198, "skipped": 0, "failed": 0, "errors": 0}, 0, True, None),
        ({"passed": 190, "skipped": 8, "failed": 0, "errors": 0}, 0, False, "skipped_tests_forbidden_in_shared_profile"),
        ({"passed": 197, "skipped": 0, "failed": 1, "errors": 0}, 1, False, "failed_tests_present"),
        ({"passed": 0, "skipped": 0, "failed": 0, "errors": 0}, 0, False, "no_tests_passed"),
        ({"passed": 10, "skipped": 0, "failed": 0, "errors": 1}, 0, False, "error_tests_present"),
    ],
)
def test_verify_zero_skip_summary_rejects_skips_and_failures(
    counts, exit_code, expected_ok, expected_reason
):
    result = run_shared_profile.verify_zero_skip_summary(counts, exit_code)
    assert result["ok"] is expected_ok
    if expected_reason is None:
        assert result["reasons"] == []
    else:
        assert expected_reason in result["reasons"]


def test_resolve_extra_paths_cli_and_env_and_missing_dir(tmp_path: Path):
    src_dir = tmp_path / "apifit_proto"
    site_dir = tmp_path / "site"
    src_dir.mkdir()
    site_dir.mkdir()

    env = {
        "URIBUS_APIFIT_SRC": str(src_dir),
        "URIBUS_APIFIT_SITE_PACKAGES": os.pathsep.join([str(site_dir), str(site_dir)]),
    }
    resolved = run_shared_profile.resolve_extra_paths(env=env)
    assert resolved == [str(src_dir.resolve()), str(site_dir.resolve())]

    resolved_cli = run_shared_profile.resolve_extra_paths(
        apifit_src=str(src_dir),
        extra_site=[str(site_dir), str(src_dir)],
        env={},
    )
    assert resolved_cli == [str(src_dir.resolve()), str(site_dir.resolve())]

    with pytest.raises(ValueError, match="does not exist"):
        run_shared_profile.resolve_extra_paths(apifit_src=str(tmp_path / "missing"))


def test_build_pythonpath_prepends_src_and_extra_paths(tmp_path: Path):
    repo_root = tmp_path / "repo"
    (repo_root / "src").mkdir(parents=True)
    extra = [str(tmp_path / "apifit"), str(tmp_path / "site")]
    existing = os.pathsep.join([str(tmp_path / "site"), str(tmp_path / "tail")])
    built = run_shared_profile.build_pythonpath(repo_root, extra, existing=existing)
    assert built.split(os.pathsep) == [
        str((repo_root / "src").resolve()),
        str(tmp_path / "apifit"),
        str(tmp_path / "site"),
        str(tmp_path / "tail"),
    ]


def test_cli_probe_only_exits_2_when_missing_apifit(monkeypatch, capsys):
    monkeypatch.setattr(
        run_shared_profile,
        "_run_subprocess_probe",
        lambda _env, _cwd: {
            "schema": run_shared_profile.SCHEMA,
            "ready": False,
            "required_modules": list(run_shared_profile.REQUIRED_MODULES),
            "available_modules": ["uribus", "urtlog"],
            "missing_modules": ["apifit", "apifit.engine", "apifit.mapping", "jsonschema"],
            "versions": {"uribus": "0.3.0", "apifit": None},
            "execution_authority": False,
            "acceptance_granted": False,
        },
    )
    code = run_shared_profile.main(["--probe-only"])
    assert code == 2
    out = capsys.readouterr().out
    assert '"ready": false' in out
    assert '"executionAuthority": false' in out
