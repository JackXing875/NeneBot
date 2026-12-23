"""Checks a character against the test messages in its `evals.yaml`.

    - message: 今天有点累
      expect: [休息, 辛苦, 早点]   # the reply should contain at least one of these

Run it with `nenebot evaluate`, for example after changing the samples or the card.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from pydantic import Field

from nenebot.character import Character, CharacterError, PackModel, read_yaml
from nenebot.core.exceptions import NeneBotError
from nenebot.infrastructure.llm_base import BaseLLMClient
from nenebot.services.chat_orchestrator import generate_chat_turn
from nenebot.services.language_mode import possible_languages
from nenebot.services.rag_pipeline import RAGPipeline
from nenebot.services.session_store import InMemorySessionStore

_OUT_OF_CHARACTER_RE = re.compile(
    r"语言模型|(?:作为|我是)(?:一个|一名)?\s*(?:AI|人工智能)|AI\s*助手"
    r"|language model|(?:as|I'm|I am) an AI\b"
    r"|言語モデル|AIとして|AIアシスタント",
    re.IGNORECASE,
)
_DOCUMENT_LAYOUT_RE = re.compile(r"^\s*(?:#+|[-*•]|\d+[.、)])\s", re.MULTILINE)


class EvalCase(PackModel):
    message: str = Field(min_length=1)
    expect: list[str] = Field(min_length=1)


@dataclass
class Check:
    """The reply to one test message and what is wrong with it."""

    message: str
    reply: str
    problems: list[str] = field(default_factory=list)


def load_cases(character: Character) -> list[EvalCase]:
    """Read the pack's `evals.yaml`."""
    if not character.evals_path.is_file():
        raise CharacterError(f"There is no {character.evals_path}; see docs/characters.md.")
    return read_yaml(character.evals_path, list[EvalCase])


def check_samples(rag: RAGPipeline, cases: list[EvalCase]) -> list[Check]:
    """Check the sample that retrieval ranks first for each message."""
    return [_check(case, rag.retrieve(case.message, top_k=1)[0]["bot_response"]) for case in cases]


async def check_replies(rag: RAGPipeline, llm: BaseLLMClient, cases: list[EvalCase]) -> list[Check]:
    """Ask the LLM, each time in a new session, and check what it answers."""
    sessions = InMemorySessionStore()
    checks = []
    for case in cases:
        try:
            turn = await generate_chat_turn(
                query=case.message, session_id=None, top_k=3, rag=rag, llm=llm, sessions=sessions
            )
        except NeneBotError as exc:
            reason = str(exc.__cause__ or "") or exc  # a timeout has a cause without a text
            checks.append(Check(case.message, "", [f"no reply: {reason}"]))
            continue
        check = _check(case, turn.reply)
        if _OUT_OF_CHARACTER_RE.search(turn.reply):
            check.problems.append("speaks as an AI")
        if _DOCUMENT_LAYOUT_RE.search(turn.reply):
            check.problems.append("is laid out like a document")
        if turn.response_language not in possible_languages(turn.reply):
            check.problems.append("is in the wrong language")
        checks.append(check)
    return checks


def _check(case: EvalCase, reply: str) -> Check:
    check = Check(case.message, reply)
    if not any(word.lower() in reply.lower() for word in case.expect):
        check.problems.append(f"expected one of: {', '.join(case.expect)}")
    return check
