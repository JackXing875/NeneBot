"""The examples in the documentation must work as written."""

from __future__ import annotations

import re
from pathlib import Path

import pytest

from nenebot.character import load_character
from nenebot.core.config import PROJECT_ROOT
from nenebot.evaluation import load_cases
from nenebot.services.intents import IntentMatcher
from nenebot.services.sample_index import load_samples


@pytest.mark.parametrize(
    "guide",
    ["README.md", "README_ch.md", "docs/characters.md", "docs/characters_ch.md"],
)
def test_the_character_in_the_docs_loads(guide, tmp_path: Path, monkeypatch) -> None:
    text = (PROJECT_ROOT / guide).read_text(encoding="utf-8")
    blocks = re.findall(r"```(?:yaml|json)\n(.*?)```", text, re.DOTALL)
    config = "".join(b for b in blocks if "card: |" in b or b.startswith("intents:"))
    evals = "".join(b for b in blocks if b.startswith("- message:"))
    samples = "".join(b for b in blocks if b.startswith('{"messages":'))

    directory = tmp_path / "momo"
    directory.mkdir()
    (directory / "character.yaml").write_text(config, encoding="utf-8")
    (directory / "samples.jsonl").write_text(samples, encoding="utf-8")
    (directory / "evals.yaml").write_text(evals, encoding="utf-8")
    monkeypatch.setattr("nenebot.core.config.settings.characters_dir", str(tmp_path))
    character = load_character("momo")

    assert character.language == ("zh" if guide.endswith("_ch.md") else "en")
    if guide.startswith("docs/"):
        assert len(load_samples(character)) == 1
        assert len(load_cases(character)) == 2
        assert IntentMatcher(character).on_topic_only == {"confession", "rival"}
