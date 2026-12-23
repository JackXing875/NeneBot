"""Per-session chat history: the store interface and the in-memory backend."""

from __future__ import annotations

import threading
import uuid
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Protocol

from nenebot.locales import Language

ChatMessage = dict[str, str]


class SessionStore(Protocol):
    """Methods are synchronous and may be called from worker threads."""

    backend_name: str

    def get_or_create(self, session_id: str | None) -> str:
        """Return the given session id, or a new one."""

    def get_history(self, session_id: str) -> list[ChatMessage]:
        """Return a copy of the stored messages, oldest first."""

    def add_turn(self, session_id: str, user_msg: str, assistant_msg: str) -> None:
        """Append one user message and the assistant's reply."""

    def get_preferred_language(self, session_id: str) -> Language | None:
        """Return the reply language the user has asked for, if any."""

    def set_preferred_language(self, session_id: str, language: Language) -> None:
        """Remember the reply language the user has asked for."""

    def clear(self, session_id: str) -> None:
        """Forget the session."""

    def ping(self) -> bool:
        """Return whether the backend is reachable."""


@dataclass
class _Session:
    history: list[ChatMessage] = field(default_factory=list)
    language: Language | None = None


class InMemorySessionStore:
    """Process-local store; the least recently used sessions are evicted first."""

    backend_name = "memory"

    def __init__(self, max_history: int = 20, max_sessions: int = 10_000) -> None:
        self.max_history = max_history
        self.max_sessions = max_sessions
        self._sessions: OrderedDict[str, _Session] = OrderedDict()
        self._lock = threading.Lock()

    def _touch(self, session_id: str) -> _Session:
        """Return the session (creating it) and mark it most recently used."""
        session = self._sessions.pop(session_id, None) or _Session()
        self._sessions[session_id] = session
        while len(self._sessions) > self.max_sessions:
            self._sessions.popitem(last=False)
        return session

    def get_or_create(self, session_id: str | None) -> str:
        return session_id or str(uuid.uuid4())

    def get_history(self, session_id: str) -> list[ChatMessage]:
        with self._lock:
            session = self._sessions.get(session_id)
            return list(session.history) if session else []

    def add_turn(self, session_id: str, user_msg: str, assistant_msg: str) -> None:
        with self._lock:
            session = self._touch(session_id)
            session.history.append({"role": "user", "content": user_msg})
            session.history.append({"role": "assistant", "content": assistant_msg})
            session.history = session.history[-self.max_history :]

    def get_preferred_language(self, session_id: str) -> Language | None:
        with self._lock:
            session = self._sessions.get(session_id)
            return session.language if session else None

    def set_preferred_language(self, session_id: str, language: Language) -> None:
        with self._lock:
            self._touch(session_id).language = language

    def clear(self, session_id: str) -> None:
        with self._lock:
            self._sessions.pop(session_id, None)

    def ping(self) -> bool:
        return True
