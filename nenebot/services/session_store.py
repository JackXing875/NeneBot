"""Per-session chat history: the store interface and the in-memory backend."""

from __future__ import annotations

import threading
from collections import OrderedDict
from dataclasses import dataclass, field
from typing import Protocol

from nenebot.infrastructure.llm_base import ChatMessages
from nenebot.locales import Language

Replacement = tuple[ChatMessages, ChatMessages]  # the messages to replace, and the new ones


class SessionStore(Protocol):
    """Methods are synchronous and may be called from worker threads."""

    backend_name: str

    def get_history(self, session_id: str) -> ChatMessages:
        """Return a copy of the stored messages, oldest first."""

    def add_turn(
        self, session_id: str, user_msg: str, assistant_msg: str, *, replace: Replacement = ([], [])
    ) -> None:
        """Append one user message and the reply.

        Before that, `replace` the beginning of the history, unless another turn has done so.
        """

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
    history: ChatMessages = field(default_factory=list)
    language: Language | None = None


class InMemorySessionStore:
    """Process-local store; the least recently used sessions are evicted first."""

    backend_name = "memory"

    def __init__(self, max_sessions: int = 10_000) -> None:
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

    def get_history(self, session_id: str) -> ChatMessages:
        with self._lock:
            session = self._sessions.get(session_id)
            return list(session.history) if session else []

    def add_turn(
        self, session_id: str, user_msg: str, assistant_msg: str, *, replace: Replacement = ([], [])
    ) -> None:
        with self._lock:
            history = self._touch(session_id).history
            old, new = replace
            if history[: len(old)] == old:
                history[: len(old)] = new
            history += [
                {"role": "user", "content": user_msg},
                {"role": "assistant", "content": assistant_msg},
            ]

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
