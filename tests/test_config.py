from pathlib import Path

from app.config import load_settings


def test_load_settings_reads_openai_key_from_env_file_without_exposing_value(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DATA_AGENT_MODEL", raising=False)
    env_file = tmp_path / ".env"
    env_file.write_text(
        'OPENAI_API_KEY="sk-test-value"\nDATA_AGENT_MODEL="test-model"\n',
        encoding="utf-8",
    )

    settings = load_settings(env_file=env_file)

    assert settings.openai_api_key_set is True
    assert settings.model == "test-model"


def test_load_settings_reports_missing_key(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("DATA_AGENT_MODEL", raising=False)

    settings = load_settings(env_file=Path("missing.env"))

    assert settings.openai_api_key_set is False
    assert settings.model == "gpt-4.1-mini"
