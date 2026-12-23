import pytest

from nenebot.core.config import Settings, resolve_env_files


def test_settings_load_session_defaults() -> None:
    settings = Settings(_env_file=None)

    assert settings.session_backend == "memory"
    assert settings.redis_url == "redis://127.0.0.1:6379/0"
    assert settings.session_ttl_seconds == 86400


def test_settings_model_config_uses_env_file_defaults() -> None:
    assert Settings.model_config["env_file"] == (".env", ".env.dev")
    assert Settings.model_config["env_file_encoding"] == "utf-8"


def test_resolve_env_files_defaults_to_dev(monkeypatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    assert resolve_env_files() == (".env", ".env.dev")


def test_resolve_env_files_uses_selected_env(monkeypatch) -> None:
    monkeypatch.setenv("APP_ENV", "prod")
    assert resolve_env_files() == (".env", ".env.prod")


def test_settings_select_the_character(monkeypatch) -> None:
    monkeypatch.setenv("CHARACTER", "momo")
    monkeypatch.setenv("CHARACTERS_DIR", "/srv/characters")

    settings = Settings(_env_file=None)

    assert settings.character == "momo"
    assert settings.characters_dir == "/srv/characters"


def test_settings_ignore_unknown_keys_in_env_file(tmp_path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("SOME_OLD_SETTING=1\nLLM_PROVIDER= DeepSeek \n", encoding="utf-8")

    settings = Settings(_env_file=str(env_file))

    assert settings.llm_provider == "deepseek"


def test_settings_parse_lists(monkeypatch) -> None:
    monkeypatch.setenv("API_AUTH_TOKENS", "a, b,,")
    monkeypatch.setenv("CORS_ALLOW_ORIGINS", "http://a.test, http://b.test")

    settings = Settings(_env_file=None)

    assert settings.auth_tokens == ["a", "b"]
    assert settings.cors_origins == ["http://a.test", "http://b.test"]


@pytest.mark.parametrize(
    ("configured", "tokens"),
    [
        ({"llm_provider": "ollama"}, 8192),
        # The address of another server may still be in the .env.
        ({"llm_provider": "claude", "openai_compat_base_url": "http://localhost:1234/v1"}, 16384),
        ({"llm_provider": "deepseek"}, 16384),
        ({"llm_provider": "openai", "openai_compat_base_url": "http://localhost:1234/v1"}, 4096),
        # The README of v0.9 suggested `deepseek` for every OpenAI-compatible server.
        ({"llm_provider": "deepseek", "openai_compat_base_url": "http://localhost:1234/v1"}, 4096),
        ({"llm_provider": "openai", "llm_context_tokens": 32768}, 32768),
    ],
)
def test_the_default_context_suits_the_server(configured, tokens) -> None:
    assert Settings(_env_file=None, **configured).context_tokens == tokens


@pytest.mark.parametrize(("limit", "context", "reserved"), [(512, 8192, 512), (4096, 8192, 2048)])
def test_the_reply_may_take_a_quarter_of_the_context(limit, context, reserved) -> None:
    settings = Settings(_env_file=None, llm_max_tokens=limit, llm_context_tokens=context)

    assert settings.reply_tokens == reserved
