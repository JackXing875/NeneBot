"""Turns scripts and transcripts into dialogue samples, for `nenebot extract-samples`.

Every line of the character becomes a sample: the reply to the last line that someone
else said before it. Two formats are understood:

    Name: what they say             A transcript. Lines without a name are skipped.

    [0x0000002A]Name                A KiriKiri script (*.ks.txt). A name stands on its own
    ;[0x0000002A]Translated name    line before the dialogue, and a translation, if there
    [0x0000002B]「Dialogue」          is one, follows after a semicolon.
    ;[0x0000002B]「Translation」
"""

from __future__ import annotations

import json
import re
from collections import Counter
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from nenebot.character import Character, read_text
from nenebot.services.sample_index import load_samples

_TRANSCRIPT_LINE = re.compile(r"\s*([^:：]{1,40}?)\s*[:：]\s*(.*\S)\s*")
_SCRIPT_LINE = re.compile(r"(;?)\[(0x[0-9A-Fa-f]+)\](?:%[^;]*;)?\s*(.*\S)\s*")
_SCRIPT_NAME = re.compile(r"[\w・＆？]{1,16}")

Names = tuple[str, ...]  # a speaker's name and, if there is one, its translation


@dataclass
class Extraction:
    """What `extract_samples` found."""

    samples: list[tuple[str, str]] = field(default_factory=list)  # the new ones
    known: int = 0  # already in the pack, or repeated in the files
    excluded: int = 0  # by the pack's `exclude_samples`
    others: Counter[str] = field(default_factory=Counter)  # lines per other speaker


def extract_samples(character: Character, files: Iterable[Path], names: set[str]) -> Extraction:
    """Collect the (message, reply) pairs in which the speaker called `names` replies."""
    result = Extraction()
    seen = set(load_samples(character))
    for file in files:
        message = ""
        for speaker, text in _read_lines(file, original=character.language == "ja"):
            if names.isdisjoint(speaker):
                message = text
                result.others[speaker[-1]] += 1
            elif message:
                sample = (message, text)
                if sample in seen:
                    result.known += 1
                elif character.excludes(*sample):
                    result.excluded += 1
                else:
                    seen.add(sample)
                    result.samples.append(sample)
    return result


def append_samples(character: Character, samples: Iterable[tuple[str, str]]) -> None:
    """Add samples at the end of the pack's samples.jsonl. What is there stays as it is."""
    path = character.samples_path
    text = read_text(path) if path.is_file() else ""
    with path.open("a", encoding="utf-8") as file:
        if text and not text.endswith("\n"):
            file.write("\n")
        for user, reply in samples:
            messages = [{"role": "user", "content": user}, {"role": "assistant", "content": reply}]
            file.write(json.dumps({"messages": messages}, ensure_ascii=False) + "\n")


def _read_lines(file: Path, original: bool) -> Iterator[tuple[Names, str]]:
    """Yield (speaker, text) for each line of dialogue; `original` prefers it to a translation."""
    text = read_text(file)
    if file.name.endswith(".ks.txt"):
        yield from _read_script(text, original)
        return
    for line in text.splitlines():
        if match := _TRANSCRIPT_LINE.fullmatch(line):
            name, said = match.groups()
            yield (name,), re.sub(r"^[「『“](.*)[」』”]$", r"\1", said)


def _read_script(text: str, original: bool) -> Iterator[tuple[Names, str]]:
    source: dict[str, str] = {}
    translation: dict[str, str] = {}
    for line in text.splitlines():
        if match := _SCRIPT_LINE.fullmatch(line):
            semicolon, index, content = match.groups()
            (translation if semicolon else source)[index] = content

    wanted = source if original or not translation else translation
    speaker: Names = ()
    for index, content in source.items():
        if content.startswith(("「", "『")):
            if speaker and index in wanted:
                yield speaker, re.sub(r"^[「『]|[」』]$", "", wanted[index])
        elif _SCRIPT_NAME.fullmatch(content):
            speaker = (content, translation[index]) if index in translation else (content,)
