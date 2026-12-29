"""Local launcher configuration errors and explicit mock-only bootstrap."""

import pytest

from langgraph_fin_agent.api import __main__ as launcher
from langgraph_fin_agent.api.contracts import WebSettings


def test_missing_principals_has_actionable_error(monkeypatch, capsys):
    monkeypatch.delenv("AGENTTRADE_WEB_PRINCIPALS", raising=False)
    monkeypatch.setattr("sys.argv", ["api", "--port", "8000"])
    with pytest.raises(SystemExit) as error:
        launcher.main()
    assert error.value.code == 2
    message = capsys.readouterr().err
    assert "AGENTTRADE_WEB_PRINCIPALS" in message and "--demo" in message
    assert "Traceback" not in message


def test_configuration_requires_principals_even_outside_launcher(monkeypatch):
    monkeypatch.delenv("AGENTTRADE_WEB_PRINCIPALS", raising=False)
    with pytest.raises(ValueError, match="AGENTTRADE_WEB_PRINCIPALS"):
        WebSettings.from_env()


def test_invalid_configuration_does_not_echo_credentials(monkeypatch, capsys):
    marker = "sensitive-config-token-not-for-logs"
    monkeypatch.setenv(
        "AGENTTRADE_WEB_PRINCIPALS", '[{"token":"' + marker + '","role":"invalid"}]'
    )
    monkeypatch.setattr("sys.argv", ["api"])
    with pytest.raises(SystemExit):
        launcher.main()
    output = capsys.readouterr()
    assert marker not in output.err + output.out


def test_explicit_demo_ignores_live_provider_environment(monkeypatch, capsys):
    captured = {}
    monkeypatch.setenv("AGENTTRADE_WEB_BACKEND", "alpaca-paper")
    monkeypatch.setenv("AGENTTRADE_FINANCIAL_PROVIDER", "fmp")
    monkeypatch.setenv("AGENTTRADE_LLM_PROVIDER", "openai")
    monkeypatch.setenv("AGENTTRADE_WEB_DIRECTORY", "do-not-use")
    monkeypatch.setenv("AGENTTRADE_WEB_PRINCIPALS", "invalid-json")
    monkeypatch.setattr("sys.argv", ["api", "--demo", "--port", "8005"])
    monkeypatch.setattr(
        launcher.secrets, "token_urlsafe", lambda n: "synthetic-test-token-" + "x" * 32
    )

    def create(settings):
        captured["settings"] = settings
        return "test-app"

    monkeypatch.setattr("langgraph_fin_agent.api.app.create_app", create)
    monkeypatch.setattr(
        "uvicorn.run", lambda app, **kwargs: captured.update(app=app, **kwargs)
    )
    launcher.main()
    settings = captured["settings"]
    assert settings.backend == "mock"
    assert str(settings.directory).replace("\\", "/") == "data/web-demo"
    assert (
        settings.research.llm_provider
        == settings.research.financial_provider
        == settings.research.rag_embedding
        == "mock"
    )
    assert settings.principals[0].role == "operator"
    assert captured["host"] == "127.0.0.1" and captured["workers"] == 1
    assert captured["access_log"] is False
    output = capsys.readouterr().out
    assert "http://127.0.0.1:8005/ui" in output and "Temporary login token" in output


def test_normal_configured_launch_never_prints_token(monkeypatch, capsys):
    marker = "configured-private-token-" + "a" * 32
    monkeypatch.setenv(
        "AGENTTRADE_WEB_PRINCIPALS",
        '[{"actor":"human","role":"operator","token":"' + marker + '"}]',
    )
    monkeypatch.setattr("sys.argv", ["api"])
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    launcher.main()
    output = capsys.readouterr()
    assert marker not in output.out + output.err


def test_invalid_port_fails_before_startup(monkeypatch, capsys):
    monkeypatch.setattr("sys.argv", ["api", "--demo", "--port", "70000"])
    with pytest.raises(SystemExit):
        launcher.main()
    assert "--port must be" in capsys.readouterr().err


def test_kimi_requires_its_own_key(monkeypatch, capsys):
    monkeypatch.delenv("NVIDIA_API_KEY", raising=False)
    monkeypatch.setattr("sys.argv", ["api", "--kimi"])
    with pytest.raises(SystemExit):
        launcher.main()
    assert "NVIDIA_API_KEY" in capsys.readouterr().err


def test_paper_bootstrap_uses_real_data_and_only_paper_broker(monkeypatch, capsys):
    captured = {}
    monkeypatch.delenv("AGENTTRADE_NODE_TIMEOUT", raising=False)
    monkeypatch.delenv("AGENTTRADE_RUN_TIMEOUT", raising=False)
    for name in (
        "NVIDIA_API_KEY",
        "FMP_API_KEY",
        "ALPACA_API_KEY",
        "ALPACA_SECRET_KEY",
    ):
        monkeypatch.setenv(name, "synthetic-secret")
    monkeypatch.setenv("ALPACA_PAPER", "true")
    monkeypatch.setattr("sys.argv", ["api", "--paper"])
    monkeypatch.setattr(
        "langgraph_fin_agent.api.app.create_app",
        lambda settings: captured.update(settings=settings),
    )
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    launcher.main()
    settings = captured["settings"]
    assert settings.backend == "alpaca-paper"
    assert settings.directory.name == "web-paper" and settings.account == "paper"
    assert settings.research.llm_provider == "nvidia"
    assert settings.research.financial_provider == "fmp"
    assert settings.research.node_timeout == 120
    assert settings.research.run_timeout == 300
    assert "synthetic-secret" not in capsys.readouterr().out


def test_kimi_respects_explicit_bounded_timeouts(monkeypatch):
    captured = {}
    monkeypatch.setenv("NVIDIA_API_KEY", "synthetic-secret")
    monkeypatch.setenv("AGENTTRADE_NODE_TIMEOUT", "75")
    monkeypatch.setenv("AGENTTRADE_RUN_TIMEOUT", "240")
    monkeypatch.setattr("sys.argv", ["api", "--kimi"])
    monkeypatch.setattr(
        "langgraph_fin_agent.api.app.create_app",
        lambda settings: captured.update(settings=settings),
    )
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    launcher.main()
    assert captured["settings"].research.node_timeout == 75
    assert captured["settings"].research.run_timeout == 240


@pytest.mark.parametrize("timeout", ["0", "121", "invalid"])
def test_kimi_rejects_invalid_timeout_without_echo(monkeypatch, capsys, timeout):
    monkeypatch.setenv("NVIDIA_API_KEY", "synthetic-secret")
    monkeypatch.setenv("AGENTTRADE_NODE_TIMEOUT", timeout)
    monkeypatch.setattr("sys.argv", ["api", "--kimi"])
    with pytest.raises(SystemExit):
        launcher.main()
    assert "Invalid research timeouts" in capsys.readouterr().err


@pytest.mark.parametrize(
    "missing", ["FMP_API_KEY", "ALPACA_API_KEY", "ALPACA_SECRET_KEY", "live"]
)
def test_paper_rejects_missing_credentials_and_live_mode(monkeypatch, missing):
    for name in (
        "NVIDIA_API_KEY",
        "FMP_API_KEY",
        "ALPACA_API_KEY",
        "ALPACA_SECRET_KEY",
    ):
        monkeypatch.setenv(name, "synthetic-secret")
    monkeypatch.setenv("ALPACA_PAPER", "false" if missing == "live" else "true")
    if missing != "live":
        monkeypatch.delenv(missing)
    monkeypatch.setattr("sys.argv", ["api", "--paper"])
    with pytest.raises(SystemExit):
        launcher.main()


def test_explicit_env_file_preserves_process_precedence(monkeypatch, db_path):
    env_file = db_path / ".env"
    env_file.write_text("FMP_API_KEY=synthetic-file-value\n", encoding="utf-8")
    monkeypatch.setenv("FMP_API_KEY", "synthetic-process-value")
    monkeypatch.setattr("sys.argv", ["api", "--demo", "--env-file", str(env_file)])
    monkeypatch.setattr("langgraph_fin_agent.api.app.create_app", lambda settings: None)
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    launcher.main()
    import os

    assert os.environ["FMP_API_KEY"] == "synthetic-process-value"


def test_kimi_bootstrap_preserves_mock_broker_and_hides_key(monkeypatch, capsys):
    captured = {}
    marker = "synthetic-private-nvidia-key"
    monkeypatch.setenv("NVIDIA_API_KEY", marker)
    monkeypatch.setenv("AGENTTRADE_WEB_BACKEND", "alpaca-paper")
    monkeypatch.setenv("AGENTTRADE_RAG_EMBEDDING", "openai")
    monkeypatch.setattr("sys.argv", ["api", "--kimi"])
    monkeypatch.setattr(
        "langgraph_fin_agent.api.app.create_app",
        lambda settings: captured.update(settings=settings),
    )
    monkeypatch.setattr("uvicorn.run", lambda *args, **kwargs: None)
    launcher.main()
    settings = captured["settings"]
    assert settings.research.llm_provider == "nvidia"
    assert settings.research.model == "nvidia/nemotron-3.5-super-vl-120b-a12b"
    assert (
        settings.backend
        == settings.research.financial_provider
        == settings.research.rag_embedding
        == "mock"
    )
    assert settings.directory.name == "web-kimi"
    output = capsys.readouterr().out
    assert marker not in output and "Temporary login token" in output
