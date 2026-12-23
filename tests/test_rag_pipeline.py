from __future__ import annotations

from typing import Any

import pytest

from nenebot.services.rag_pipeline import RAGPipeline
from tests.fakes import FakeEmbeddingService


class StubVectorStore:
    """Returns the given (message, reply, similarity) samples, best match first."""

    def __init__(self, *samples: tuple[str, str, float]) -> None:
        self.samples = sorted(samples, key=lambda sample: sample[2], reverse=True)

    def search(self, query_embedding: list[float], top_k: int = 3) -> list[dict[str, Any]]:
        return [
            {"query_text": message, "bot_response": reply, "similarity_score": score}
            for message, reply, score in self.samples[:top_k]
        ]


@pytest.fixture
def best_reply(make_character):
    """Return the reply of the sample that ranks first for a message."""

    def rank(query: str, *samples: tuple[str, str, float], **fields: Any) -> str:
        pipeline = RAGPipeline(
            make_character(**fields),
            StubVectorStore(*samples),  # type: ignore[arg-type]
            FakeEmbeddingService(),  # type: ignore[arg-type]
        )
        return str(pipeline.retrieve(query, top_k=1)[0]["bot_response"])

    return rank


def test_without_samples_nothing_is_retrieved(make_character) -> None:
    pipeline = RAGPipeline(make_character(), StubVectorStore(), None)  # type: ignore[arg-type]

    messages, samples = pipeline.process_query("今天有点累", 3, [], "zh")

    assert samples == []
    assert messages[-1] == {"role": "user", "content": "【用户消息】\n今天有点累"}


def test_a_fitting_reply_beats_a_slightly_closer_message(best_reply) -> None:
    reply = best_reply(
        "今天有点累",
        ("今天真累", "是吗？我倒觉得刚刚好。", 0.84),
        ("最近好累", "那今天就早点休息吧？", 0.79),
    )

    assert reply == "那今天就早点休息吧？"


def test_a_message_with_the_same_mood_beats_a_slightly_closer_one(best_reply) -> None:
    reply = best_reply(
        "今天有点累",
        ("今天有点冷", "是吗？我倒觉得刚刚好。", 0.82),
        ("最近好累", "看得出来，你走路都在晃。", 0.79),
    )

    assert reply == "看得出来，你走路都在晃。"


def test_topics_of_the_pack_steer_the_ranking(best_reply) -> None:
    samples = [
        ("你周末做什么", "睡觉，还有睡觉。", 0.74),
        ("观测站忙吗", "晴天的晚上才忙，要一直看着望远镜。", 0.66),
    ]
    intents = {"work": {"keywords": ["观测站", "望远镜"], "reply_keywords": ["望远镜"]}}

    assert best_reply("观测站周末开吗", *samples) == "睡觉，还有睡觉。"
    assert best_reply("观测站周末开吗", *samples, intents=intents).startswith("晴天的晚上")


def test_on_topic_only_samples_wait_for_the_user_to_raise_the_topic(best_reply) -> None:
    samples = [
        ("你以前在哪里上学", "转学前的事……现在还不想说。", 0.8),
        ("你在哪里上学", "就在河对面，走路十分钟。", 0.75),
    ]
    intents = {"past": {"keywords": ["转学前"], "on_topic_only": True}}

    assert best_reply("你在哪上学", *samples, intents=intents).startswith("就在河对面")
    assert best_reply("转学前你在哪上学", *samples, intents=intents).startswith("转学前的事")


def test_very_short_replies_rank_lower(best_reply) -> None:
    reply = best_reply(
        "你吃早饭了吗", ("吃早饭了吗", "嗯。", 0.8), ("吃过了吗", "吃了，是豆沙包！", 0.75)
    )

    assert reply == "吃了，是豆沙包！"


def test_distant_samples_are_used_only_when_nothing_is_close(make_character) -> None:
    def retrieve(*samples: tuple[str, str, float]) -> list[str]:
        pipeline = RAGPipeline(
            make_character(),
            StubVectorStore(*samples),  # type: ignore[arg-type]
            FakeEmbeddingService(),  # type: ignore[arg-type]
        )
        return [sample["query_text"] for sample in pipeline.retrieve("问题")]

    assert retrieve(("近", "回答一二三四五", 0.7), ("远", "回答一二三四五", 0.4)) == ["近"]
    assert retrieve(("远", "回答一二三四五", 0.4)) == ["远"]
