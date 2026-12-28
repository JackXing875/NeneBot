from __future__ import annotations

import asyncio

import pytest

from nenebot import cli
from nenebot.character import CharacterError
from nenebot.evaluation import EvalCase, check_replies, check_samples, load_cases
from tests.fakes import FakeLLMClient, FakeRAGPipeline

CASES = [EvalCase(message="你喜欢吃什么", expect=["拉面", "咖喱"])]


def reply_problems(make_character, reply: str) -> list[str]:
    rag = FakeRAGPipeline(make_character())
    [check] = asyncio.run(check_replies(rag, FakeLLMClient([reply]), CASES))
    assert check.reply == reply
    return check.problems


def test_cases_are_read_from_the_pack(make_character) -> None:
    character = make_character()
    with pytest.raises(CharacterError, match=r"evals\.yaml"):
        load_cases(character)

    character.evals_path.write_text("- message: 早上好\n  expect: [早, 困]\n", encoding="utf-8")
    assert load_cases(character) == [EvalCase(message="早上好", expect=["早", "困"])]

    character.evals_path.write_text("- message: 早上好\n  expected: [早]\n", encoding="utf-8")
    with pytest.raises(CharacterError, match=r"0\.expected"):
        load_cases(character)


def test_check_samples_looks_at_the_best_sample(make_character) -> None:
    rag = FakeRAGPipeline(make_character())

    [found] = check_samples(rag, CASES)
    [missed] = check_samples(rag, [EvalCase(message="?", expect=["咖喱"])])

    assert (found.reply, found.problems) == ("我喜欢拉面……", [])
    assert missed.problems == ["expected one of: 咖喱"]


@pytest.mark.parametrize(
    ("reply", "problem"),
    [
        ("拉面！……你也喜欢吗？", None),
        ("面包。", "expected one of"),
        ("作为一个AI，我没法吃拉面。", "speaks as an AI"),
        ("我喜欢：\n1. 拉面\n2. 咖喱", "document"),
        ("I like 拉面, how about you?", "wrong language"),
    ],
)
def test_check_replies_notices_replies_that_break_character(make_character, reply, problem) -> None:
    problems = reply_problems(make_character, reply)

    if problem is None:
        assert problems == []
    else:
        assert len(problems) == 1 and problem in problems[0]


def test_a_failed_request_does_not_stop_the_evaluation(make_character) -> None:
    rag = FakeRAGPipeline(make_character())
    llm = FakeLLMClient([], fail_with=RuntimeError("declined"))

    checks = asyncio.run(check_replies(rag, llm, CASES * 2))

    assert [check.problems for check in checks] == [["no reply: declined"]] * 2


def test_evaluate_command_reports_replies(make_character, monkeypatch, capsys) -> None:
    character = make_character("momo")
    character.evals_path.write_text("- message: 早上好\n  expect: [早]\n", encoding="utf-8")
    monkeypatch.setattr(cli.settings, "character", "momo")
    monkeypatch.setattr("nenebot.runtime.create_llm_client", lambda: FakeLLMClient(["早呀"]))

    assert cli.main(["evaluate"]) == 0
    assert "--live" in capsys.readouterr().out

    assert cli.main(["evaluate", "--live"]) == 0
    output = capsys.readouterr().out
    assert "ok  早上好 -> 早呀" in output
    assert "1/1 passed" in output
