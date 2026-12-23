import fakeredis

from nenebot.services.session_store import InMemorySessionStore
from nenebot.services.session_store_redis import RedisSessionStore


def test_in_memory_session_store_trims_to_max_history() -> None:
    store = InMemorySessionStore(max_history=4)
    session_id = store.get_or_create(None)

    store.add_turn(session_id, "u1", "a1")
    store.add_turn(session_id, "u2", "a2")
    store.add_turn(session_id, "u3", "a3")

    assert store.get_history(session_id) == [
        {"role": "user", "content": "u2"},
        {"role": "assistant", "content": "a2"},
        {"role": "user", "content": "u3"},
        {"role": "assistant", "content": "a3"},
    ]


def test_in_memory_session_store_persists_language_preference() -> None:
    store = InMemorySessionStore(max_history=4)
    session_id = store.get_or_create(None)

    store.set_preferred_language(session_id, "ja")

    assert store.get_preferred_language(session_id) == "ja"

    store.clear(session_id)
    assert store.get_preferred_language(session_id) is None


def test_redis_session_store_persists_and_clears() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSessionStore(
        redis_url="redis://unused",
        character_id="momo",
        max_history=4,
        ttl_seconds=60,
        client=client,
    )
    session_id = store.get_or_create(None)

    store.add_turn(session_id, "hello", "world")
    store.set_preferred_language(session_id, "en")
    assert store.get_history(session_id) == [
        {"role": "user", "content": "hello"},
        {"role": "assistant", "content": "world"},
    ]
    assert store.get_preferred_language(session_id) == "en"
    assert client.ttl(f"nenebot:momo:session:{session_id}") > 0

    store.clear(session_id)
    assert store.get_history(session_id) == []
    assert store.get_preferred_language(session_id) is None


def test_redis_session_store_keeps_the_language_as_long_as_the_conversation() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    store = RedisSessionStore("redis://unused", "momo", ttl_seconds=60, client=client)
    store.set_preferred_language("s", "en")
    client.expire("nenebot:momo:session-lang:s", 1)

    store.add_turn("s", "hello", "world")

    assert client.ttl("nenebot:momo:session-lang:s") == 60


def test_in_memory_session_store_evicts_least_recently_used_sessions() -> None:
    store = InMemorySessionStore(max_history=4, max_sessions=2)
    store.add_turn("a", "u", "a")
    store.add_turn("b", "u", "a")
    store.add_turn("a", "u2", "a2")  # "a" is now the most recent
    store.add_turn("c", "u", "a")

    assert store.get_history("b") == []
    assert len(store.get_history("a")) == 4
    assert len(store.get_history("c")) == 2


def test_in_memory_session_store_reads_do_not_create_sessions() -> None:
    store = InMemorySessionStore(max_sessions=1)
    store.add_turn("kept", "u", "a")

    store.get_history("unknown")
    store.get_preferred_language("unknown")

    assert store.get_history("kept")
    assert store.ping() is True


def test_redis_sessions_belong_to_one_character() -> None:
    client = fakeredis.FakeRedis(decode_responses=True)
    momo = RedisSessionStore("redis://unused", "momo", client=client)
    sakura = RedisSessionStore("redis://unused", "sakura", client=client)

    momo.add_turn("telegram:1", "hello", "world")

    assert momo.get_history("telegram:1")
    assert sakura.get_history("telegram:1") == []


def test_redis_session_store_ping() -> None:
    store = RedisSessionStore(
        "redis://unused", "momo", client=fakeredis.FakeRedis(decode_responses=True)
    )

    assert store.ping() is True
