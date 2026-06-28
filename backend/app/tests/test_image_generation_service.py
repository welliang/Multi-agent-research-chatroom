import base64
import json

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.db_models import FileRecord, ModelConfig
from app.services.image_generation_service import ImageGenerationService
from app.utils.crypto_utils import encrypt_secret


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


def add_model(app, **overrides):
    defaults = {
        "provider": "openai_responses",
        "display_name": "Image Provider",
        "model_name": "gpt-4.1",
        "version_label": "openai",
        "base_url": "https://api.openai.com/v1",
        "encrypted_api_key": encrypt_secret("sk-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
        "enabled": True,
        "support_vision": True,
        "timeout_seconds": 120,
    }
    defaults.update(overrides)
    model = ModelConfig(**defaults)
    db.session.add(model)
    db.session.commit()
    return model


def test_openai_compatible_image_generation_saves_base64_output(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class Response:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"b64_json": base64.b64encode(b"png-bytes").decode("ascii")}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        assert url == "https://api.openai.com/v1/images/generations"
        assert headers["Authorization"] == "Bearer sk-test"
        assert json["model"] == "gpt-image-2"
        assert json["prompt"] == "draw a clean research diagram"
        assert json["size"] == "1024x1024"
        assert json["output_format"] == "png"
        assert "response_format" not in json
        assert timeout == 120
        return Response()

    monkeypatch.setattr("app.services.image_generation_service.requests.post", fake_post)

    with app.app_context():
        model = add_model(app)
        result = ImageGenerationService.generate(model.id, "draw a clean research diagram")

        assert result["image_model"] == "gpt-image-2"
        assert result["outputs"][0]["file_type"] == "png"
        assert (tmp_path / "outputs" / result["outputs"][0]["relative_path"]).read_bytes() == b"png-bytes"


def test_doubao_image_generation_uses_ark_images_endpoint_and_saves_base64(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class PostResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"b64_json": base64.b64encode(b"downloaded-png").decode("ascii")}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        assert url == "https://ark.cn-beijing.volces.com/api/v3/images/generations"
        assert headers["Authorization"] == "Bearer ark-test"
        assert json["model"] == "doubao-seedream-5-0-260128"
        assert json["prompt"] == "生成一张科研聊天室界面概念图"
        assert json["size"] == "2K"
        assert json["response_format"] == "b64_json"
        assert json["stream"] is False
        assert json["watermark"] is False
        assert json["output_format"] == "png"
        assert json["sequential_image_generation"] == "disabled"
        return PostResponse()

    monkeypatch.setattr("app.services.image_generation_service.requests.post", fake_post)

    with app.app_context():
        model = add_model(
            app,
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
        )
        result = ImageGenerationService.generate(model.id, "生成一张科研聊天室界面概念图", size="2K")

        assert result["provider_family"] == "doubao"
        assert result["image_model"] == "doubao-seedream-5-0-260128"
        assert result["max_images"] == 1
        assert result["outputs"][0]["file_type"] == "png"
        assert (tmp_path / "outputs" / result["outputs"][0]["relative_path"]).read_bytes() == b"downloaded-png"


def test_doubao_legacy_seedream_lite_id_maps_to_current_model():
    model = type("Model", (), {"model_name": "doubao-seed-2-0-lite-260428", "base_url": "https://ark.cn-beijing.volces.com/api/v3", "version_label": "doubao"})()

    resolved = ImageGenerationService._resolve_image_model(model, "doubao-seedream-5-0-lite-260128")

    assert resolved == "doubao-seedream-5-0-260128"


def test_doubao_image_generation_attaches_reference_image(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    source = tmp_path / "reference.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\nreference")

    class PostResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"b64_json": base64.b64encode(b"generated").decode("ascii")}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        assert json["image"].startswith("data:image/png;base64,")
        assert json["sequential_image_generation"] == "auto"
        assert json["sequential_image_generation_options"] == {"max_images": 4}
        assert json["tools"] == [{"type": "web_search"}]
        return PostResponse()

    monkeypatch.setattr("app.services.image_generation_service.requests.post", fake_post)

    with app.app_context():
        model = add_model(
            app,
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
        )
        record = FileRecord(
            file_name="reference.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        result = ImageGenerationService.generate(model.id, "生成类似图片", size="2K", file_ids=[record.id], max_images=4, web_search=True)

        assert result["outputs"][0]["file_type"] == "png"
        assert result["reference_image_count"] == 1
        assert result["sequential_image_generation"] == "auto"
        assert result["web_search"] is True


def test_generate_image_route_returns_downloadable_output(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class PostResponse:
        def raise_for_status(self):
            return None

        def json(self):
            return {"data": [{"b64_json": base64.b64encode(b"route-image").decode("ascii")}]}

    def fake_post(url, headers=None, json=None, timeout=None):
        assert url == "https://ark.cn-beijing.volces.com/api/v3/images/generations"
        assert json["model"] == "doubao-seedream-5-0-260128"
        return PostResponse()

    monkeypatch.setattr("app.services.image_generation_service.requests.post", fake_post)

    with app.app_context():
        model = add_model(
            app,
            display_name="Doubao",
            model_name="doubao-seed-2-0-lite-260428",
            version_label="doubao",
            base_url="https://ark.cn-beijing.volces.com/api/v3",
            encrypted_api_key=encrypt_secret("ark-test", app.config["API_KEY_ENCRYPTION_SECRET"]),
        )
        model_id = model.id

    with app.test_client() as client:
        response = client.post(
            "/api/v1/tools/generate_image",
            json={"model_id": model_id, "prompt": "draw a research image", "size": "2K"},
        )
        payload = response.get_json()["data"]
        relative_path = payload["outputs"][0]["relative_path"]
        downloaded = client.get(f"/api/v1/tools/outputs/download?path={relative_path}")

        assert response.status_code == 200
        assert payload["outputs"][0]["file_type"] == "png"
        assert downloaded.status_code == 200
        assert downloaded.data == b"route-image"
