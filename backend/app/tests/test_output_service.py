import json

import pytest

from app import create_app
from app.config import Config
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


def test_output_service_saves_lists_and_rejects_traversal(tmp_path):
    app = make_app(tmp_path)

    with app.app_context():
        saved = OutputService.save_text_output("report.md", "# Result")
        outputs = OutputService.list_outputs()
        resolved = OutputService.resolve_output(saved["relative_path"])

        assert saved["file_name"] == "report.md"
        assert outputs[0]["relative_path"] == saved["relative_path"]
        assert resolved.read_text(encoding="utf-8") == "# Result"
        with pytest.raises(ValueError):
            OutputService.resolve_output("../secret.txt")


def test_output_download_route_returns_saved_file(tmp_path):
    app = make_app(tmp_path)

    with app.app_context():
        saved = OutputService.save_binary_output("figure.png", b"image-bytes")

    with app.test_client() as client:
        response = client.get(f"/api/v1/tools/outputs/download?path={saved['relative_path']}")
        blocked = client.get("/api/v1/tools/outputs/download?path=../secret.txt")

        assert response.status_code == 200
        assert response.data == b"image-bytes"
        assert blocked.status_code == 400
