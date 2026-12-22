from __future__ import annotations

from pathlib import Path

import pytest

from nenebot import cli
from nenebot.extraction import append_samples, extract_samples
from nenebot.services.sample_index import load_samples

TRANSCRIPT = """\
桃桃：谁在外面？
（雨下得很大。）
小明: 今天好累
桃桃：「快坐下！」
桃桃：肉桂卷还是热的。
小明：……
桃桃：嗯？
"""

SCRIPT = """\
[0x00000000]太郎
;[0x00000000]太郎
[0x00000001]%sound;「疲れた……」
;[0x00000001]「好累……」

[0x00000002]もも
;[0x00000002]桃桃
[0x00000003]「座って。『焼きたて』だよ」
;[0x00000003]「坐吧，是『刚出炉』的」

[0x00000004]ドアが開いた。
;[0x00000004]门开了。

[0x00000005]？？？
;[0x00000005]？？？
[0x00000006]「こんばんは」
;[0x00000006]「晚上好」
[0x00000007]もも
;[0x00000007]桃桃
[0x00000008]「いらっしゃい」
"""


@pytest.fixture
def momo(make_character, monkeypatch):
    monkeypatch.setattr(cli.settings, "character", "momo")
    return make_character("momo")


@pytest.fixture
def transcript(tmp_path: Path) -> Path:
    path = tmp_path / "transcript.txt"
    path.write_text(TRANSCRIPT, encoding="utf-8")
    return path


def test_a_transcript_pairs_each_line_with_what_someone_else_said(momo, transcript) -> None:
    found = extract_samples(momo, [transcript], {"桃桃"})

    assert found.samples == [
        ("今天好累", "快坐下！"),
        ("今天好累", "肉桂卷还是热的。"),
        ("……", "嗯？"),
    ]
    assert found.others == {"小明": 2}


@pytest.mark.parametrize(
    ("language", "name", "expected"),
    [
        ("zh", "桃桃", [("好累……", "坐吧，是『刚出炉』的")]),
        ("ja", "もも", [("疲れた……", "座って。『焼きたて』だよ"), ("こんばんは", "いらっしゃい")]),
    ],
)
def test_a_script_is_read_in_the_characters_language(
    make_character, tmp_path: Path, language, name, expected
) -> None:
    script = tmp_path / "route.ks.txt"
    script.write_text(SCRIPT, encoding="utf-8")

    found = extract_samples(make_character(language=language), [script], {name})

    assert found.samples == expected  # the last line has no translation
    assert "？？？" in found.others


def test_known_and_excluded_samples_are_left_out(make_character, transcript) -> None:
    momo = make_character(samples=[("今天好累", "快坐下！")], exclude_samples=["(?m)^…+$"])

    found = extract_samples(momo, [transcript, transcript], {"桃桃"})

    assert found.samples == [("今天好累", "肉桂卷还是热的。")]
    assert (found.known, found.excluded) == (3, 2)


def test_new_samples_go_after_the_ones_that_are_there(make_character) -> None:
    momo = make_character(samples=[("你好", "你来啦？")])  # the file ends without a line break

    append_samples(momo, [("今天好累", "快坐下！")])

    assert load_samples(momo) == [("你好", "你来啦？"), ("今天好累", "快坐下！")]


def test_the_command_can_be_repeated_and_tried_out_first(momo, transcript, capsys) -> None:
    assert cli.main(["extract-samples", str(transcript.parent), "--dry-run"]) == 0
    assert "今天好累 -> 快坐下！" in capsys.readouterr().out
    assert not momo.samples_path.exists()

    for _ in range(2):
        assert cli.main(["extract-samples", str(transcript)]) == 0
    assert "0 new samples for 桃桃, 3 known" in capsys.readouterr().out
    assert len(load_samples(momo)) == 3


def test_an_unknown_speaker_lists_the_others(momo, transcript, capsys) -> None:
    assert cli.main(["extract-samples", str(transcript), "--speaker", "Momo"]) == 1

    assert "Choose the character with --speaker. Others found: 桃桃 (4), 小明 (2)." in (
        capsys.readouterr().err
    )


@pytest.mark.parametrize(
    ("content", "problem"),
    [
        ("没有名字的一行".encode(), "No dialogue was found"),
        ("桃桃：你好".encode("gb18030"), "UTF-8"),
    ],
)
def test_files_that_cannot_be_used_are_explained(momo, tmp_path, capsys, content, problem) -> None:
    path = tmp_path / "notes.txt"
    path.write_bytes(content)

    assert cli.main(["extract-samples", str(path)]) == 1
    assert problem in capsys.readouterr().err


def test_a_missing_file_is_explained(momo, capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["extract-samples", "nowhere.txt"])

    assert "nowhere.txt does not exist" in capsys.readouterr().err
