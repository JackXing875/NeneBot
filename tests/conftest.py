from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from nenebot.infrastructure.faiss_store import FaissVectorStore
from nenebot.infrastructure.llm_base import BaseLLMClient
from nenebot.main import create_app
from nenebot.runtime import RuntimeServices
from nenebot.services.session_store import InMemorySessionStore, SessionStore
from tests.fakes import FakeLLMClient, FakeRAGPipeline

ClientFactory = Callable[..., TestClient]


@pytest.fixture
def fake_rag_pipeline() -> FakeRAGPipeline:
    return FakeRAGPipeline()


@pytest.fixture
def fake_llm_client() -> FakeLLMClient:
    return FakeLLMClient()


@pytest.fixture
def fake_session_store() -> InMemorySessionStore:
    return InMemorySessionStore(max_history=6)


@pytest.fixture
def fake_vector_store(tmp_path: Path) -> FaissVectorStore:
    return FaissVectorStore(
        512, str(tmp_path / "faiss_index.bin"), str(tmp_path / "knowledge_base.json")
    )


@pytest.fixture
def make_client(
    fake_rag_pipeline: FakeRAGPipeline,
    fake_session_store: InMemorySessionStore,
    fake_vector_store: FaissVectorStore,
) -> Iterator[ClientFactory]:
    """Build a TestClient for the real app (middleware, auth, handlers) with fake services.

    Patch `settings` before calling the factory: the app reads it when it is built.
    """
    clients: list[TestClient] = []

    def factory(
        llm: BaseLLMClient | None = None, session_store: SessionStore | None = None
    ) -> TestClient:
        services = RuntimeServices(
            vector_store=fake_vector_store,
            rag_pipeline=fake_rag_pipeline,  # type: ignore[arg-type]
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
