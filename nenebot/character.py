"""Character packs: `characters/<id>/` holds everything that makes a character.

    character.yaml   name, card, greeting and optional settings (`CharacterFile`)
    persona.md       optional background notes for the prompt; HTML comments are left out
    samples.jsonl    optional dialogue samples (ChatML, one exchange per line)
    evals.yaml       optional test messages for `nenebot evaluate`
    assets/          optional images for the web UI: sprite.* and background.*

The format is documented in docs/characters.md.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal, Self, TypeVar

import yaml
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    TypeAdapter,
    ValidationError,
    model_validator,
)

from nenebot.core.config import settings
from nenebot.locales import LOCALES, Language, Locale

_ID_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_IMAGE_SUFFIXES = (".png", ".webp", ".jpg", ".jpeg", ".gif", ".svg")

T = TypeVar("T")


class CharacterError(Exception):
    """A character pack is missing or broken. The message says what to fix."""


class PackModel(BaseModel):
    """Base for what packs contain. Unknown keys are errors, so that typos are noticed."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Intent(PackModel):
    """A mood or topic, recognized by keywords, that steers which samples are picked."""

    keywords: list[str] = Field(min_length=1)
    reply_keywords: list[str] = []  # prefer samples whose reply has one of these
    on_topic_only: bool = False  # avoid samples about this until the user brings it up


class Messages(PackModel):
    """What the web UI shows, in character, when something goes wrong."""

    error: str = ""
    rate_limited: str = ""
    offline: str = ""


class CharacterFile(PackModel):
    """The contents of character.yaml."""

    schema_version: Literal[1] = 1
    name: str = Field(min_length=1)
    short_name: str = ""  # default: name
    user_name: str = ""  # what the character calls the user; default depends on language
    language: Language = "zh"
    greeting: str = Field(min_length=1)
    card: str = Field(min_length=1)
    rules: list[str] = []  # added to the engine's own rules (nenebot/locales.py)
    messages: Messages = Messages()
    intents: dict[str, Intent] = {}  # added to the built-in ones (services/intents.py)
    exclude_samples: list[re.Pattern[str]] = []  # samples matching one are not used

    @model_validator(mode="after")
    def _fill_in_defaults(self) -> Self:
        locale = LOCALES[self.language]
        self.short_name = self.short_name or self.name
        self.user_name = self.user_name or locale.user_name
        self.messages = Messages(
            error=self.messages.error or locale.error.format(name=self.short_name),
            rate_limited=self.messages.rate_limited or locale.rate_limited,
            offline=self.messages.offline or locale.offline,
        )
        return self


class Character(CharacterFile):
    """A loaded character pack."""

    id: str
    directory: Path
    persona: str = ""

    @property
    def locale(self) -> Locale:
        return LOCALES[self.language]

    @property
    def samples_path(self) -> Path:
        return self.directory / "samples.jsonl"

    @property
    def evals_path(self) -> Path:
        return self.directory / "evals.yaml"

    @property
    def assets_dir(self) -> Path:
        return self.directory / "assets"

    def excludes(self, user: str, reply: str) -> bool:
        """Return whether `exclude_samples` rules out this sample."""
        return any(pattern.search(f"{user}\n{reply}") for pattern in self.exclude_samples)

    def image(self, name: Literal["sprite", "background"]) -> Path | None:
        """Return the pack's `assets/<name>.*` image, if it has one."""
        candidates = (self.assets_dir / f"{name}{suffix}" for suffix in _IMAGE_SUFFIXES)
        return next((path for path in candidates if path.is_file()), None)


def character_ids() -> list[str]:
    """Return the ids of the packs in `CHARACTERS_DIR`."""
    paths = Path(settings.characters_dir).glob("*/character.yaml")
    return sorted(path.parent.name for path in paths)


def load_character(character_id: str | None = None) -> Character:
    """Load a pack from `CHARACTERS_DIR`; without an id, the one `CHARACTER` names."""
    character_id = character_id or settings.character
    directory = Path(settings.characters_dir) / character_id
    if not _ID_RE.fullmatch(character_id) or not (directory / "character.yaml").is_file():
        raise CharacterError(
            f'There is no character "{character_id}" in {settings.characters_dir} '
            f"(available: {', '.join(character_ids()) or 'none'})."
        )

    config = read_yaml(directory / "character.yaml", CharacterFile)
    return Character(
        **dict(config),
        id=character_id,
        directory=directory,
        persona=_read_persona(directory / "persona.md"),
    )


def read_yaml(path: Path, schema: type[T]) -> T:
    """Read a YAML file of a pack. `CharacterError` says what is wrong with it."""
    try:
        return TypeAdapter(schema).validate_python(yaml.safe_load(read_text(path)))
    except yaml.YAMLError as exc:
        raise CharacterError(f"{path} is not valid YAML: {exc}") from exc
    except ValidationError as exc:
        lines = [f"{path} needs fixing:"]
        for error in exc.errors():
            field = ".".join(str(part) for part in error["loc"]) or "file"
            unknown = error["type"] == "extra_forbidden"
            lines.append(
                f"  {field}: {'unknown field, check the spelling' if unknown else error['msg']}"
            )
        raise CharacterError("\n".join(lines)) from exc


def _read_persona(path: Path) -> str:
    """Return the notes without HTML comments and the gaps these leave."""
    if not path.is_file():
        return ""
    text = _HTML_COMMENT_RE.sub("", read_text(path))
    return re.sub(r"\n\s*\n", "\n\n", text).strip()


def read_text(path: Path) -> str:
    """Read a UTF-8 file. `CharacterError` says so if it is not one."""
    try:
        return path.read_text(encoding="utf-8-sig")  # -sig: Windows editors may add a BOM
    except UnicodeDecodeError as exc:
        raise CharacterError(f"{path} must be saved as UTF-8.") from exc
