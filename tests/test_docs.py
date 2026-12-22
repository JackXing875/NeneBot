"""The examples in the documentation must work as written."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest
import yaml

from nenebot.character import load_character
from nenebot.core.config import PROJECT_ROOT
from nenebot.evaluation import load_cases
from nenebot.extraction import extract_samples
from nenebot.services.intents import IntentMatcher
from nenebot.services.sample_index import load_samples


@pytest.mark.parametrize(("suffix", "language"), [(".md", "en"), ("_ch.md", "zh")])
@pytest.mark.parametrize(
    ("guide", "samples", "cases", "secret"),
    [
        ("README", 0, 0, set()),
        ("docs/characters", 1, 2, {"rival"}),
        ("docs/tutorial", 7, 3, {"lanterns"}),
    ],
)
def test_the_character_in_the_docs_works(
    guide, samples, cases, secret, suffix, language, tmp_path: Path, monkeypatch
) -> None:
    text = (PROJECT_ROOT / f"{guide}{suffix}").read_text(encoding="utf-8")
    config: dict[str, Any] = {}
    evals: list[Any] = []
    for block in map(yaml.safe_load, re.findall(r"```yaml\n(.*?)```", text, re.DOTALL)):
        if isinstance(block, list):
            evals += block
        else:
            config |= block  # a later step replaces what an earlier one wrote
    dialogue = re.findall(r'```json\n(\{"messages":.*?)```', text, re.DOTALL)

    directory = tmp_path / "momo"
    directory.mkdir()
    (directory / "character.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    (directory / "samples.jsonl").write_text("".join(dialogue), encoding="utf-8")
    (directory / "evals.yaml").write_text(yaml.safe_dump(evals), encoding="utf-8")
    monkeypatch.setattr("nenebot.core.config.settings.characters_dir", str(tmp_path))
    character = load_character("momo")

    assert character.language == language
    assert len(load_samples(character)) == samples
    assert len(load_cases(character)) == cases
    assert IntentMatcher(character).on_topic_only == {"confession"} | secret


@pytest.mark.parametrize("guide", ["docs/characters.md", "docs/characters_ch.md"])
def test_the_transcript_in_the_docs_is_understood(guide, make_character, tmp_path: Path) -> None:
    text = (PROJECT_ROOT / guide).read_text(encoding="utf-8")
    example = re.search(r"```text\n((?:Customer|客人).*?)```", text, re.DOTALL)
    assert example
    transcript = tmp_path / "transcript.txt"
    transcript.write_text(example[1], encoding="utf-8")

    found = extract_samples(make_character(), [transcript], {"Momo", "桃桃"})

    assert len(found.samples) == 1
