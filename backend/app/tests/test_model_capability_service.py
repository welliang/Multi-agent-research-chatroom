import base64
import json
from types import SimpleNamespace

from app import create_app
from app.adapters.provider_asset_adapter import ProviderAssetAdapter
from app.config import Config
from app.extensions import db
from app.models.db_models import FileRecord
from app.services.model_capability_service import ModelCapabilityService
from app.services.model_service import MODEL_PRESETS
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


def model(**overrides):
    defaults = {
        "provider": "openai_compatible",
        "base_url": "https://api.example.test/v1",
        "model_name": "example-model",
        "version_label": "custom",
        "support_files": False,
        "support_vision": False,
        "support_tools": False,
    }
    defaults.update(overrides)
    return SimpleNamespace(**defaults)


def test_deepseek_capability_is_local_context_only():
    capability = ModelCapabilityService.capability_for_model(
        model(provider="deepseek", base_url="https://api.deepseek.com", model_name="deepseek-v4-flash", version_label="deepseek")
    )

    assert capability["provider_family"] == "deepseek"
    assert capability["input"]["native_file_api"] is False
    assert capability["input"]["direct_extensions"] == []
    assert "本地解析" in capability["badges"]
    assert capability["outputs"]["web_search"] is False
    assert "联网" not in capability["badges"]


def test_doubao_pro_preset_routes_multimodal_but_not_ppt_file_generation():
    preset = next((item for item in MODEL_PRESETS if item["preset_id"] == "doubao-pro"), None)

    assert preset
    assert preset["model_name"] == "doubao-seed-2-0-pro-260215"
    capability = ModelCapabilityService.capability_for_model(
        model(
            provider=preset["provider"],
            base_url=preset["base_url"],
            model_name=preset["model_name"],
            version_label=preset["version_label"],
            support_vision=preset["support_vision"],
            support_files=preset["support_files"],
            support_tools=preset["support_tools"],
        )
    )

    assert capability["provider_family"] == "doubao"
    assert capability["input"]["native_file_strategy"] == "ark_responses_multimodal"
    assert capability["outputs"]["image_generation"] is True
    assert capability["outputs"]["presentation_generation"] is False
    assert capability["outputs"]["code_execution_files"] is False
    assert capability["outputs"]["web_search"] is True
    assert "联网" in capability["badges"]


def test_doubao_image_upload_is_native_candidate(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "chart.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")

    with app.app_context():
        record = FileRecord(
            file_name="chart.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        plan = ProviderAssetAdapter.build_file_delivery_plan(
            model(
                provider="openai_responses",
                base_url="https://ark.cn-beijing.volces.com/api/v3",
                model_name="doubao-seed-2-0-lite-260428",
                version_label="doubao",
                support_vision=True,
            ),
            [record.id],
        )

        assert plan["provider_family"] == "doubao"
        assert plan["items"][0]["strategy"] == "native_candidate"


def test_inline_base64_artifact_is_saved(tmp_path):
    app = make_app(tmp_path)
    payload = {
        "output": [
            {
                "type": "image_generation_call",
                "mime_type": "image/png",
                "filename": "plot.png",
                "b64_json": base64.b64encode(b"png-bytes-for-artifact").decode("ascii"),
            }
        ]
    }

    with app.app_context():
        saved = ProviderAssetAdapter.ingest_inline_artifacts(payload)
        outputs = OutputService.list_outputs()

        assert saved[0]["file_name"] == "plot.png"
        assert outputs[0]["file_name"] == "plot.png"


def test_doubao_image_upload_builds_native_input_block(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "chart.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")

    with app.app_context():
        record = FileRecord(
            file_name="chart.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_responses_input(
            model(
                provider="openai_responses",
                base_url="https://ark.cn-beijing.volces.com/api/v3",
                model_name="doubao-seed-2-0-lite-260428",
                version_label="doubao",
                support_vision=True,
            ),
            [record.id],
        )

        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["type"] == "input_image"
        assert native_input["content_blocks"][0]["image_url"].startswith("data:image/png;base64,")


def test_openai_pdf_upload_builds_native_input_file_block(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "paper.pdf"
    source.write_bytes(b"%PDF-1.4\n%%EOF")

    with app.app_context():
        record = FileRecord(
            file_name="paper.pdf",
            file_type="pdf",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_responses_input(
            model(
                provider="openai_responses",
                base_url="https://api.openai.com/v1",
                model_name="gpt-4.1",
                version_label="openai",
                support_files=True,
            ),
            [record.id],
        )

        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["type"] == "input_file"
        assert native_input["content_blocks"][0]["filename"] == "paper.pdf"
        assert native_input["content_blocks"][0]["file_data"].startswith("data:application/pdf;base64,")


def test_non_responses_model_uses_local_context_fallback_for_files(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "notes.txt"
    source.write_text("local evidence", encoding="utf-8")

    with app.app_context():
        record = FileRecord(
            file_name="notes.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_responses_input(
            model(
                provider="deepseek",
                base_url="https://api.deepseek.com",
                model_name="deepseek-v4-flash",
                version_label="deepseek",
            ),
            [record.id],
        )

        assert native_input["content_blocks"] == []
        assert native_input["plan"]["items"][0]["strategy"] == "local_context"


def test_qwen_vision_model_builds_chat_compatible_image_block(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "chart.webp"
    source.write_bytes(b"RIFFxxxxWEBP")

    with app.app_context():
        record = FileRecord(
            file_name="chart.webp",
            file_type="webp",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_model_input(
            model(
                provider="qwen",
                base_url="https://dashscope.aliyuncs.com/compatible-mode/v1",
                model_name="qwen-vl-plus",
                version_label="qwen",
            ),
            [record.id],
        )

        assert native_input["plan"]["provider_family"] == "qwen"
        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["type"] == "input_image"
        assert native_input["content_blocks"][0]["image_url"].startswith("data:image/webp;base64,")


def test_registered_vision_glm_enables_image_direct_upload(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "figure.jpg"
    source.write_bytes(b"\xff\xd8\xff")

    with app.app_context():
        record = FileRecord(
            file_name="figure.jpg",
            file_type="jpg",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_model_input(
            model(
                provider="openai_compatible",
                base_url="https://api.z.ai/api/paas/v4",
                model_name="glm-5.1-vision",
                version_label="zai",
                support_vision=True,
            ),
            [record.id],
        )

        assert native_input["plan"]["provider_family"] == "zai"
        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["image_url"].startswith("data:image/jpeg;base64,")


def test_non_vision_chat_model_keeps_image_as_local_context(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "figure.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")

    with app.app_context():
        record = FileRecord(
            file_name="figure.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_model_input(
            model(
                provider="deepseek",
                base_url="https://api.deepseek.com",
                model_name="deepseek-v4-flash",
                version_label="deepseek",
            ),
            [record.id],
        )

        assert native_input["content_blocks"] == []
        assert native_input["plan"]["items"][0]["strategy"] == "local_context"


def test_anthropic_pdf_upload_builds_document_block(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "paper.pdf"
    source.write_bytes(b"%PDF-1.4\n%%EOF")

    with app.app_context():
        record = FileRecord(
            file_name="paper.pdf",
            file_type="pdf",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_model_input(
            model(
                provider="anthropic",
                base_url="https://api.anthropic.com/v1",
                model_name="claude-sonnet-4-5",
                version_label="anthropic",
                support_files=True,
                support_vision=True,
            ),
            [record.id],
        )

        assert native_input["plan"]["provider_family"] == "anthropic"
        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["type"] == "input_document"
        assert native_input["content_blocks"][0]["media_type"] == "application/pdf"


def test_gemini_pdf_upload_builds_inline_file_block(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "paper.pdf"
    source.write_bytes(b"%PDF-1.4\n%%EOF")

    with app.app_context():
        record = FileRecord(
            file_name="paper.pdf",
            file_type="pdf",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()

        native_input = ProviderAssetAdapter.build_native_model_input(
            model(
                provider="gemini",
                base_url="https://generativelanguage.googleapis.com/v1beta",
                model_name="gemini-3.5-flash",
                version_label="gemini",
                support_files=True,
                support_vision=True,
            ),
            [record.id],
        )

        assert native_input["plan"]["provider_family"] == "gemini"
        assert native_input["plan"]["items"][0]["strategy"] == "native_attached"
        assert native_input["content_blocks"][0]["type"] == "input_file"
        assert native_input["content_blocks"][0]["media_type"] == "application/pdf"


def test_url_artifact_is_downloaded_to_outputs(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class Response:
        content = b"downloaded-bytes"

        def raise_for_status(self):
            return None

    def fake_get(url, headers=None, timeout=None):
        assert url == "https://example.test/report.pdf"
        assert headers == {"Authorization": "Bearer sk-test"}
        assert timeout == 30
        return Response()

    monkeypatch.setattr("app.adapters.provider_asset_adapter.requests.get", fake_get)

    with app.app_context():
        saved = ProviderAssetAdapter.ingest_inline_artifacts(
            {"artifact": {"file_name": "report.pdf", "download_url": "https://example.test/report.pdf"}},
            model_config=model(provider="openai_responses"),
            api_key="sk-test",
        )

        assert saved[0]["file_name"] == "report.pdf"
        assert (tmp_path / "outputs" / "report.pdf").read_bytes() == b"downloaded-bytes"


def test_file_reference_artifact_is_saved_as_manifest(tmp_path):
    app = make_app(tmp_path)

    with app.app_context():
        saved = ProviderAssetAdapter.ingest_inline_artifacts(
            {"artifact": {"file_name": "provider-file.json", "file_id": "file_123", "mime_type": "application/pdf"}}
        )

        assert saved[0]["file_name"] == "provider-file.json"
        manifest = (tmp_path / "outputs" / "provider-file.json").read_text(encoding="utf-8")
        assert "file_123" in manifest


def test_markdown_image_url_is_saved_and_rewritten(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class Response:
        content = b"image-bytes"
        headers = {"Content-Type": "image/png"}

        def raise_for_status(self):
            return None

    def fake_get(url, headers=None, timeout=None):
        assert url == "https://example.test/generated.png"
        assert "Authorization" not in (headers or {})
        assert timeout == 60
        return Response()

    monkeypatch.setattr("app.adapters.provider_asset_adapter.requests.get", fake_get)

    with app.app_context():
        result = ProviderAssetAdapter.ingest_markdown_image_artifacts(
            "done\n![Generated](https://example.test/generated.png)"
        )

        assert result["outputs"][0]["file_type"] == "png"
        assert "/api/v1/tools/outputs/download?path=" in result["content"]
        assert "https://example.test/generated.png" not in result["content"]


def test_markdown_file_url_is_saved_and_rewritten(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class Response:
        content = b"pptx-bytes"
        headers = {"Content-Type": "application/vnd.openxmlformats-officedocument.presentationml.presentation"}

        def raise_for_status(self):
            return None

    def fake_get(url, headers=None, timeout=None):
        assert url == "https://example.test/slides.pptx"
        assert "Authorization" not in (headers or {})
        assert timeout == 60
        return Response()

    monkeypatch.setattr("app.adapters.provider_asset_adapter.requests.get", fake_get)

    with app.app_context():
        result = ProviderAssetAdapter.ingest_markdown_artifacts(
            "文件已完成：[slides.pptx](https://example.test/slides.pptx)"
        )

        assert result["outputs"][0]["file_type"] == "pptx"
        assert (tmp_path / "outputs" / result["outputs"][0]["relative_path"]).read_bytes() == b"pptx-bytes"
        assert "/api/v1/tools/outputs/download?path=" in result["content"]
        assert "https://example.test/slides.pptx" not in result["content"]


def test_data_url_artifact_is_saved_to_outputs(tmp_path):
    app = make_app(tmp_path)
    data_url = "data:text/csv;base64," + base64.b64encode(b"a,b\n1,2\n").decode("ascii")

    with app.app_context():
        saved = ProviderAssetAdapter.ingest_inline_artifacts({"file_name": "table.csv", "file_data": data_url})

        assert saved[0]["file_name"] == "table.csv"
        assert (tmp_path / "outputs" / "table.csv").read_text(encoding="utf-8") == "a,b\n1,2\n"


def test_url_without_file_name_uses_url_basename_when_extension_is_supported(tmp_path, monkeypatch):
    app = make_app(tmp_path)

    class Response:
        content = b"xlsx-bytes"

        def raise_for_status(self):
            return None

    def fake_get(url, headers=None, timeout=None):
        assert url == "https://example.test/results.xlsx?token=abc"
        return Response()

    monkeypatch.setattr("app.adapters.provider_asset_adapter.requests.get", fake_get)

    with app.app_context():
        saved = ProviderAssetAdapter.ingest_inline_artifacts({"url": "https://example.test/results.xlsx?token=abc"})

        assert saved[0]["file_type"] == "xlsx"
        assert saved[0]["file_name"].startswith("results")
