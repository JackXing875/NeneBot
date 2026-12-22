from __future__ import annotations

from pathlib import Path

import pytest

from nenebot.character import CharacterError, character_ids, load_character
from nenebot.core.config import PROJECT_ROOT, settings
from nenebot.evaluation import load_cases
from nenebot.locales import LOCALES
from nenebot.services.intents import IntentMatcher
from nenebot.services.prompt import build_system_prompt
from nenebot.services.sample_index import load_samples


def write_yaml(text: str) -> Path:
    """Replace the character.yaml of the pack made by `make_character`."""
    path = Path(settings.characters_dir) / "momo" / "character.yaml"
    path.write_text(text, encoding="utf-8")
    return path


def test_optional_fields_have_defaults_in_the_characters_language(make_character) -> None:
    character = make_character(name="Momo", language="en")

    assert character.short_name == "Momo"
    assert character.user_name == "User"
    assert character.messages.error == "(Momo lost the thread for a moment...)"
    assert character.messages.offline == LOCALES["en"].offline


def test_fields_from_the_pack_replace_the_defaults(make_character) -> None:
    character = make_character(
        short_name="小桃", user_name="前辈", messages={"error": "诶……我刚才说到哪了？"}
    )

    assert character.short_name == "小桃"
    assert character.user_name == "前辈"
    assert character.messages.error == "诶……我刚才说到哪了？"
    assert character.messages.offline == LOCALES["zh"].offline


def test_persona_leaves_out_html_comments(make_character) -> None:
    character = make_character(persona="# 性格\n\n<!-- 写给自己看的\n备注 -->\n\n怕生。\n")

    assert character.persona == "# 性格\n\n怕生。"


def test_images_are_found_by_name_whatever_their_format(make_character) -> None:
    character = make_character(assets=("sprite.svg", "notes.txt"))

    sprite = character.image("sprite")
    assert sprite is not None and sprite.name == "sprite.svg"
    assert character.image("background") is None


def test_mistakes_are_reported_by_field(make_character) -> None:
    make_character()
    path = write_yaml("name: 桃桃\ngreting: 你来啦？\ncard: 你是桃桃。\nlanguage: fr\n")

    with pytest.raises(CharacterError) as error:
        load_character("momo")

    message = str(error.value)
    assert str(path) in message
    assert "greting: unknown field" in message
    assert "greeting: Field required" in message
    assert "language" in message


@pytest.mark.parametrize("text", ["name: [桃桃", "", "- 桃桃"])
def test_files_that_are_not_a_yaml_mapping_are_errors(make_character, text) -> None:
    make_character()
    write_yaml(text)

    with pytest.raises(CharacterError, match=r"character\.yaml"):
        load_character("momo")


@pytest.mark.parametrize("character_id", ["nobody", "../characters/momo", "momo/../momo"])
def test_unknown_ids_list_the_available_packs(make_character, character_id) -> None:
    make_character()
    make_character("sakura")

    with pytest.raises(CharacterError, match="momo, sakura"):
        load_character(character_id)


def test_the_setting_selects_the_character(make_character, monkeypatch) -> None:
    make_character("sakura", name="小樱")
    monkeypatch.setattr(settings, "character", "sakura")

    assert load_character().name == "小樱"


@pytest.mark.parametrize(
    "character_id", sorted(p.parent.name for p in PROJECT_ROOT.glob("characters/*/character.yaml"))
)
def test_packs_in_the_repository_are_valid(character_id) -> None:
    assert character_id in character_ids()

    character = load_character(character_id)
    matcher = IntentMatcher(character)

    assert character.card in build_system_prompt(character, [], character.language)
    if character.evals_path.is_file():
        assert load_cases(character)
    for name, intent in character.intents.items():
        assert name in matcher.find(intent.keywords[0])


def test_the_example_character_is_complete() -> None:
    guyu = load_character("guyu")

    assert load_samples(guyu)
    assert load_cases(guyu)
    assert guyu.image("sprite") and guyu.image("background")


@pytest.mark.parametrize(
    ("message", "reply", "excluded"),
    [
        ("……", "怎么了？", True),
        ("你在听吗", "嗯……", True),
        ("那、那个……", "请慢慢说。", True),
        ("那个人是谁", "不认识。", False),
        ("你好", "早上好！\n\n今天也请多关照。", False),
    ],
)
def test_nene_leaves_out_samples_without_words(message, reply, excluded) -> None:
    patterns = load_character("nene").exclude_samples

    assert any(pattern.search(f"{message}\n{reply}") for pattern in patterns) is excluded
