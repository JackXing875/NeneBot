from __future__ import annotations

import json

import fakeredis
import pytest

from nenebot.services.session_store import InMemorySessionStore, SessionStore
from nenebot.services.session_store_redis import RedisSessionStore


def redis_store(character_id: str = "momo", client: fakeredis.FakeRedis | None = None):
    client = client or fakeredis.FakeRedis(decode_responses=True)
    return RedisSessionStore("redis://unused", character_id, ttl_seconds=60, client=client)


@pytest.fixture(params=[InMemorySessionStore, redis_store])
def store(request) -> SessionStore:
    return request.param()


def test_sessions_keep_the_conversation_and_the_language(store) -> None:
    assert store.get_history("s") == []

    store.add_turn("s", "hello", "world")
    store.set_preferred_language("s", "en")

    assert store.get_history("s") == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "world"},
    ]
    assert store.get_preferred_language("s") == "en"
    assert store.ping() is True

    store.clear("s")
    assert store.get_history("s") == []
    assert store.get_preferred_language("s") is None


def test_a_new_turn_can_replace_the_oldest_messages(store) -> None:
    for n in range(3):
        store.add_turn("s", f"u{n}", f"a{n}")

    oldest = store.get_history("s")[:4]
    shorter = [{"role": "user", "content": "1"}, {"role": "assistant", "content": "1"}]
    for _ in range(2):  # the second time, they are gone already
        store.add_turn("s", "u3", "a3", replace=(oldest, shorter))

    contents = [m["content"] for m in store.get_history("s")]
    assert contents == ["1", "1", "u2", "a2"] + ["u3", "a3"] * 2


def test_in_memory_sessions_evict_the_least_recently_used() -> None:
    store = InMemorySessionStore(max_sessions=2)
    store.add_turn("a", "u", "a")
    store.add_turn("b", "u", "a")
    store.add_turn("a", "u2", "a2")  # "a" is now the most recent
    store.add_turn("c", "u", "a")

    assert store.get_history("b") == []
    assert len(store.get_history("a")) == 4
    assert len(store.get_history("c")) == 2


def test_in_memory_reads_do_not_create_sessions() -> None:
    store = InMemorySessionStore(max_sessions=1)
    store.add_turn("kept", "u", "a")

    store.get_history("unknown")
    store.get_preferred_language("unknown")

    assert store.get_history("kept")


def test_redis_sessions_expire_as_a_whole() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    store = redis_store(client=client)
    store.set_preferred_language("s", "en")
    client.expire("nenebot:momo:session-lang:s", 1)

    store.add_turn("s", "hello", "world")

    assert client.ttl("nenebot:momo:session:s") == 60
    assert client.ttl("nenebot:momo:session-lang:s") == 60


def test_redis_sessions_can_be_kept_forever() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSessionStore("redis://unused", "momo", ttl_seconds=0, client=client)

    store.add_turn("s", "hello", "world")

    assert client.ttl("nenebot:momo:session:s") == -1


def test_redis_sessions_belong_to_one_character() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)

    redis_store("momo", client).add_turn("telegram:1", "hello", "world")

    assert redis_store("momo", client).get_history("telegram:1")
    assert redis_store("sakura", client).get_history("telegram:1") == []


def test_redis_sessions_from_v0_9_start_with_a_message_of_the_user() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    old = [("assistant", "a0"), ("user", "u1"), ("assistant", "a1")]  # SESSION_MAX_HISTORY was odd
    messages = [{"role": role, "content": content} for role, content in old]
    client.set("nenebot:momo:session:s", json.dumps(messages))

    assert redis_store(client=client).get_history("s") == messages[1:]
