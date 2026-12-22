from __future__ import annotations

import urllib.error

import pytest

from nenebot import cli


def test_dev_runs_the_serve_command_with_reload() -> None:
    command = cli.build_backend_command(host="127.0.0.1", port=8010)

    args = cli.build_parser().parse_args(command[3:])
    assert command[1:3] == ["-m", "nenebot"]
    assert (args.handler, args.host, args.port, args.reload) == (
        cli.run_serve,
        "127.0.0.1",
        8010,
        True,
    )


def test_frontend_command_uses_the_resolved_npm_path(monkeypatch) -> None:
    monkeypatch.setattr(cli.shutil, "which", lambda name: f"/opt/node/bin/{name}")

    command = cli.build_frontend_command(port=5179)

    assert command[:3] == ["/opt/node/bin/npm", "run", "dev"]
    assert command[-1] == "5179"


def test_frontend_command_explains_missing_npm(monkeypatch) -> None:
    monkeypatch.setattr(cli.shutil, "which", lambda name: None)

    with pytest.raises(RuntimeError, match="npm"):
        cli.build_frontend_command(port=5173)


@pytest.mark.parametrize(
    "command",
    ["serve", "local", "web", "dev", "telegram", "characters", "build-index", "evaluate"],
)
def test_parser_accepts_every_subcommand(command: str) -> None:
    args = cli.build_parser().parse_args([command])

    assert callable(args.handler)


def test_characters_lists_packs_and_reports_broken_ones(
    make_character, monkeypatch, capsys
) -> None:
    make_character("momo", samples=[("你好", "你好呀")], assets=("sprite.png",))
    sakura = make_character("sakura", name="小樱")
    monkeypatch.setattr(cli.settings, "character", "sakura")

    assert cli.main(["characters"]) == 0
    output = capsys.readouterr().out
    assert "  momo: 桃桃 (1 samples, sprite)\n" in output
    assert "* sakura: 小樱 (0 samples, no art)\n" in output

    (sakura.directory / "character.yaml").write_text("name: 小樱\n", encoding="utf-8")
    assert cli.main(["characters"]) == 1
    assert "greeting: Field required" in capsys.readouterr().out


@pytest.mark.parametrize("command", ["serve", "build-index", "evaluate"])
def test_an_unknown_character_is_explained(make_character, monkeypatch, capsys, command) -> None:
    make_character("momo")
    monkeypatch.setattr(cli.settings, "character", "nobody")
    monkeypatch.setattr("uvicorn.run", lambda *_, **__: pytest.fail("the server started"))

    assert cli.main([command]) == 1
    assert 'no character "nobody"' in capsys.readouterr().err


def test_build_index_without_samples_points_to_the_guide(
    make_character, monkeypatch, capsys
) -> None:
    make_character("momo")
    monkeypatch.setattr(cli.settings, "character", "momo")

    assert cli.main(["build-index"]) == 1
    assert "docs/characters.md" in capsys.readouterr().err


def test_url_responds_treats_http_errors_as_alive(monkeypatch) -> None:
    def raise_503(url: str, timeout: float) -> None:
        raise urllib.error.HTTPError(url, 503, "unavailable", {}, None)  # type: ignore[arg-type]

    monkeypatch.setattr(cli.urllib.request, "urlopen", raise_503)
    assert cli.url_responds("http://127.0.0.1:1/health")


def test_url_responds_is_false_when_nothing_listens() -> None:
    assert not cli.url_responds("http://127.0.0.1:9/health", timeout=0.5)
