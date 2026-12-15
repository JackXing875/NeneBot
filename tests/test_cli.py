from __future__ import annotations

import urllib.error

import pytest

from nenebot import cli


def test_backend_command_runs_uvicorn() -> None:
    command = cli.build_backend_command(host="127.0.0.1", port=8010, reload=True)

    assert command[1:4] == ["-m", "uvicorn", "nenebot.main:app"]
    assert "8010" in command
    assert command[-1] == "--reload"


def test_frontend_command_uses_the_resolved_npm_path(monkeypatch) -> None:
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/opt/node/bin/{name}")

    command = cli.build_frontend_command(port=5179)

    assert command[:3] == ["/opt/node/bin/npm", "run", "dev"]
    assert command[-1] == "5179"


def test_frontend_command_explains_missing_npm(monkeypatch) -> None:
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)

    with pytest.raises(RuntimeError, match="npm"):
        cli.build_frontend_command(port=5173)


@pytest.mark.parametrize("command", ["serve", "local", "web", "dev", "telegram", "build-index"])
def test_parser_accepts_every_subcommand(command: str) -> None:
    args = cli.build_parser().parse_args([command])

    assert callable(args.handler)


def test_build_index_without_a_dataset_points_to_the_data_guide(
    tmp_path, monkeypatch, capsys
) -> None:
    monkeypatch.setattr(cli.settings, "data_path", str(tmp_path / "missing.jsonl"))

    assert cli.main(["build-index"]) == 1
    assert "data/README.md" in capsys.readouterr().err


def test_url_responds_treats_http_errors_as_alive(monkeypatch) -> None:
    def raise_503(url: str, timeout: float) -> None:
        raise urllib.error.HTTPError(url, 503, "unavailable", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(cli.urllib.request, "urlopen", raise_503)
    assert cli.url_responds("http://127.0.0.1:1/health")


def test_url_responds_is_false_when_nothing_listens() -> None:
    assert not cli.url_responds("http://127.0.0.1:9/health", timeout=0.5)
