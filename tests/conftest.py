from __future__ import annotations

import json
import logging
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from nenebot.character import Character, load_character
from nenebot.core.config import Settings, settings
from nenebot.infrastructure.llm_base import BaseLLMClient
from nenebot.main import create_app
from nenebot.runtime import RuntimeServices
from nenebot.services.session_store import InMemorySessionStore, SessionStore
from tests.fakes import FakeLLMClient, FakeRAGPipeline

CharacterFactory = Callable[..., Character]
ClientFactory = Callable[..., TestClient]


@pytest.fixture(autouse=True)
def default_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """Start every test from the defaults, whatever the developer's `.env` says."""
    for name, value in Settings(_env_file=None):
        monkeypatch.setattr(settings, name, value)
    logging.getLogger().setLevel("INFO")  # set from `.env` when nenebot.main was imported


@pytest.fixture
def make_character(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> CharacterFactory:
    """Write a character pack to a temporary CHARACTERS_DIR and load it.

    Keyword arguments are fields of character.yaml, except the other files of a pack:
    `persona`, `samples` as (user, reply) pairs, and `assets` as file names.
    """
    monkeypatch.setattr(settings, "characters_dir", str(tmp_path / "characters"))
    monkeypatch.setattr(settings, "vector_store_dir", str(tmp_path / "vector_store"))

    def factory(
        character_id: str = "momo",
        *,
        persona: str = "",
        samples: list[tuple[str, str]] | None = None,
        assets: tuple[str, ...] = (),
        **fields: Any,
    ) -> Character:
        directory = tmp_path / "characters" / character_id
        (directory / "assets").mkdir(parents=True, exist_ok=True)
        config = {"name": "桃桃", "greeting": "你来啦？", "card": "你是桃桃。", **fields}
        files = {
            "character.yaml": yaml.safe_dump(config, allow_unicode=True),
            "persona.md": persona,
            **{f"assets/{name}": f"contents of {name}" for name in assets},
        }
        if samples is not None:
            files["samples.jsonl"] = "\n".join(sample_line(*pair) for pair in samples)
        for name, text in files.items():
            (directory / name).write_text(text, encoding="utf-8")
        return load_character(character_id)

    return factory


def sample_line(user: str, reply: str) -> str:
    messages = [{"role": "user", "content": user}, {"role": "assistant", "content": reply}]
    return json.dumps({"messages": messages}, ensure_ascii=False)


@pytest.fixture
def fake_session_store() -> InMemorySessionStore:
    return InMemorySessionStore()


@pytest.fixture
def make_client(
    make_character: CharacterFactory, fake_session_store: InMemorySessionStore
) -> Iterator[ClientFactory]:
    """Build a TestClient for the real app (middleware, auth, handlers) with fake services.

    Patch `settings` before calling the factory: the app reads it when it is built.
    """
    clients: list[TestClient] = []

    def factory(
        llm: BaseLLMClient | None = None,
        session_store: SessionStore | None = None,
        character: Character | None = None,
    ) -> TestClient:
        services = RuntimeServices(
            rag_pipeline=FakeRAGPipeline(character or make_character()),
            llm_client=llm or FakeLLMClient(),
            session_store=session_store or fake_session_store,
        )
        client = TestClient(create_app(services), raise_server_exceptions=False)
        client.__enter__()  # runs the lifespan
        clients.append(client)
        return client

    yield factory
    for client in clients:
        client.__exit__(None, None, None)
