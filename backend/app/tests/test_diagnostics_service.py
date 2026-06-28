import json

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.db_models import ModelConfig
from app.services.diagnostics_service import DiagnosticsService
from app.services.output_service import OutputService


def make_app(tmp_path):
    model_config_path = tmp_path / "model_configs.json"
    model_config_path.write_text(json.dumps({"models": []}), encoding="utf-8")
    test_config = type(
        "TestConfig",
        (Config,),
        {
            "TESTING": True,
            "DATA_DIR": tmp_path,
            "CONFIG_DIR": tmp_path,
            "OUTPUT_DIR": tmp_path / "outputs",
            "MODEL_CONFIG_PATH": model_config_path,
            "DATABASE_PATH": tmp_path / "test.db",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "ENABLE_DEMO_MODE": False,
            "ENABLE_AUTO_COMMENT": False,
        },
    )
    return create_app(test_config)


def add_model(**overrides):
    defaults = {
        "provider": "openai_responses",
        "display_name": "OpenAI",
        "model_name": "gpt-4.1",
        "version_label": "openai",
        "base_url": "https://api.openai.com/v1",
        "encrypted_api_key": "encrypted",
        "enabled": True,
        "support_files": True,
        "support_vision": True,
    }
    defaults.update(overrides)
    model = ModelConfig(**defaults)
    db.session.add(model)
    db.session.commit()
    return model


def test_provider_checks_uses_mocked_live_connection(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    def fake_test_connection(self, model):
        return {"status": "connected", "duration_ms": 7, "detail": "HTTP 200"}

    monkeypatch.setattr("app.services.diagnostics_service.BaseModelAdapter.test_connection", fake_test_connection)

    with app.app_context():
        add_model()
        OutputService.save_text_output("report.md", "# ok")

        result = DiagnosticsService.provider_checks(run_live_checks=True)

        assert result["summary"]["total"] == 1
        assert result["results"][0]["overall_status"] in {"passed", "ready"}
        checks = {check["key"]: check for check in result["results"][0]["checks"]}
        assert checks["connection"]["status"] == "passed"
        assert checks["connection"]["duration_ms"] == 7
        assert checks["artifact_capture"]["status"] == "passed"


def test_provider_checks_route_defaults_to_non_live(tmp_path):
    app = make_app(tmp_path)

    with app.app_context():
        add_model(provider="deepseek", display_name="DeepSeek", model_name="deepseek-v4-flash", version_label="deepseek", base_url="https://api.deepseek.com", support_files=False, support_vision=False)

    client = app.test_client()
    response = client.get("/api/v1/diagnostics/provider_checks")
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["data"]["live_checks"] is False
    assert payload["data"]["results"][0]["checks"][0]["status"] == "ready"
