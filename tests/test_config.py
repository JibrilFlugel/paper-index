import pytest

from kb.config import ConfigError, load_settings


def base_env(**extra):
    env = {"GEMINI_API_KEY": "k"}
    env.update(extra)
    return env


def test_error_when_no_key_anywhere():
    with pytest.raises(ConfigError) as error:
        load_settings(env={})
    assert "API_KEY" in str(error.value)


def test_gemini_key_wins_over_generic_api_key():
    settings = load_settings(env={"GEMINI_API_KEY": "gem", "API_KEY": "generic"})
    assert settings.api_key == "gem"


def test_generic_api_key_is_the_last_fallback():
    """The brief's docker line is `docker run -e API_KEY=*** main.py`."""
    assert load_settings(env={"API_KEY": "generic"}).api_key == "generic"
    assert load_settings(env={"GOOGLE_API_KEY": "google", "API_KEY": "generic"}).api_key == "google"


def test_blank_key_is_rejected():
    with pytest.raises(ConfigError):
        load_settings(env={"GEMINI_API_KEY": "   ", "API_KEY": ""})


def test_fallback_model_default_and_override():
    assert load_settings(env=base_env()).fallback_model == "gemini-3.5-flash-lite"
    assert load_settings(env=base_env(GEMINI_FALLBACK_MODEL="other")).fallback_model == "other"
    assert load_settings(env=base_env(GEMINI_FALLBACK_MODEL="")).fallback_model == ""


def test_chunk_settings_validated():
    assert load_settings(env=base_env(CHUNK_TOKENS="256", CHUNK_OVERLAP="32")).chunk_tokens == 256
    with pytest.raises(ConfigError):
        load_settings(env=base_env(CHUNK_OVERLAP="512"))
