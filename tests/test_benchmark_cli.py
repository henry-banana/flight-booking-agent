import json

from typer.testing import CliRunner

from flight_agent.cli.main import app
from flight_agent.evaluation.manifest import Manifest, build_manifest


def test_default_profiles_and_shuffle():
    for profile, size in {"smoke": 18, "standard": 360, "extended": 1200}.items():
        first = build_manifest(profile, {}, offline=True)
        assert len(first.run_order) == size
        assert len({item.slug() for item in first.run_order}) == size
        assert first.run_order == build_manifest(profile, {}, offline=True).run_order


def test_cli_smoke_and_resume(tmp_path):
    runner = CliRunner()
    result = runner.invoke(
        app,
        ["benchmark", "--offline", "--concurrency", "3", "--output-dir", str(tmp_path)],
    )
    assert result.exit_code == 0, result.output or result.exception
    summary = json.loads(result.output)
    assert summary["mode"] == "offline"
    assert summary["assessed"] == summary["PASS"] == 18
    resumed = runner.invoke(
        app,
        [
            "benchmark",
            "--offline",
            "--output-dir",
            str(tmp_path),
            "--resume",
            summary["experiment_id"],
        ],
    )
    assert resumed.exit_code == 0, resumed.output or resumed.exception
    assert json.loads(resumed.output)["attempted"] == 18
    run_dir = tmp_path / summary["experiment_id"]
    manifest = Manifest.model_validate_json(
        (run_dir / "manifest.json").read_text(encoding="utf-8")
    )
    marker = (
        run_dir
        / "runs"
        / manifest.run_order[0].slug()
        / "attempt-001"
        / "complete.json"
    )
    marker.unlink()
    recovered = runner.invoke(
        app,
        [
            "benchmark",
            "--offline",
            "--output-dir",
            str(tmp_path),
            "--resume",
            summary["experiment_id"],
        ],
    )
    assert recovered.exit_code == 0, recovered.output or recovered.exception
    reconciled = json.loads(recovered.output)
    assert reconciled["attempted"] == 19 and reconciled["assessed"] == 18
    assert reconciled["incomplete_attempts"] == 1


def test_live_benchmark_does_not_connect_without_profile(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    result = CliRunner().invoke(app, ["benchmark", "--live"])
    assert result.exit_code == 2
    assert "No profile selected" in result.output
