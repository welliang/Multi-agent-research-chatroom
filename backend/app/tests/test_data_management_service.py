import json

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.db_models import FileRecord, ModelConfig
from app.services.conversation_service import ConversationService
from app.services.data_management_service import DataManagementService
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
            "MODEL_CONFIG_PATH": model_config_path,
            "DATABASE_PATH": tmp_path / "test.db",
            "SQLALCHEMY_DATABASE_URI": f"sqlite:///{(tmp_path / 'test.db').as_posix()}",
            "UPLOAD_DIR": tmp_path / "uploads",
            "OUTPUT_DIR": tmp_path / "outputs",
            "LOG_DIR": tmp_path / "logs",
            "WORKSPACE_BASE_DIR": tmp_path / "workspaces",
            "ENABLE_DEMO_MODE": False,
            "ENABLE_AUTO_COMMENT": False,
        },
    )
    return create_app(test_config)


def test_data_management_overview_counts_local_assets(tmp_path):
    app = make_app(tmp_path)
    with app.app_context():
        model = ModelConfig(
            provider="openai",
            display_name="GPT",
            model_name="gpt-4.1-mini",
            version_label="openai",
            aliases=[],
            base_url="https://api.openai.com/v1",
            encrypted_api_key="encrypted-secret",
            enabled=True,
        )
        db.session.add(model)
        db.session.commit()
        conversation = ConversationService.ensure_conversation(default_model_id=model.id)
        ConversationService.add_message(conversation.id, "assistant", "answer", "assistant", model_id=model.id)
        db.session.add(
            FileRecord(
                conversation_id=conversation.id,
                file_name="paper.pdf",
                file_type="pdf",
                file_size=10,
                file_path=str(tmp_path / "paper.pdf"),
                parsed_status="done",
            )
        )
        db.session.commit()
        OutputService.save_text_output("report.md", "# report")

        overview = DataManagementService.overview()
        manifest = DataManagementService.export_manifest(include_messages=False)

        assert overview["counts"]["conversations"] == 1
        assert overview["counts"]["messages"] == 1
        assert overview["counts"]["files"] == 1
        assert overview["counts"]["outputs"] == 1
        assert overview["file_status"]["done"] == 1
        assert overview["output_types"]["md"] == 1
        assert manifest["models"][0]["has_api_key"] is True
        assert "encrypted-secret" not in json.dumps(manifest)
        assert manifest["messages"]["included"] is False


def test_data_management_routes_return_success(tmp_path):
    app = make_app(tmp_path)
    with app.test_client() as client:
        overview = client.get("/api/v1/data/overview")
        manifest = client.get("/api/v1/data/export_manifest?include_messages=true")

        assert overview.status_code == 200
        assert overview.get_json()["success"] is True
        assert manifest.status_code == 200
        assert isinstance(manifest.get_json()["data"]["messages"], list)
