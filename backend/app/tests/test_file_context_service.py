import base64
import json
import zipfile

import pytest

from app import create_app
from app.config import Config
from app.extensions import db
from app.models.db_models import FileChunk, FileRecord
from app.services.conversation_service import ConversationService
from app.services.file_service import ExtractedPage, ExtractionResult, FileService
from app.services.file_quality_service import FileQualityService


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
            "ENABLE_DEMO_MODE": False,
            "ENABLE_AUTO_COMMENT": False,
            "FILE_CHUNK_CHARS": 180,
            "FILE_CHUNK_OVERLAP": 20,
            "MAX_FILE_CONTEXT_CHARS": 900,
        },
    )
    return create_app(test_config)


def test_parse_file_stores_chunks_and_retrieves_relevant_context(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "paper.txt"
    source.write_text(
        "Abstract: edge scheduling and freshness are introduced.\n\n"
        "The reliability section discusses Lyapunov optimization and queue stability.\n\n"
        "Appendix: unrelated implementation notes.",
        encoding="utf-8",
    )

    with app.app_context():
        record = FileRecord(
            file_name="paper.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        parsed = FileService.parse_file(record.id)
        context = FileService.context_for_files([record.id], "请找 Lyapunov 和 queue stability 相关内容")

        assert parsed.parsed_status == "done"
        assert FileChunk.query.filter_by(file_id=record.id).count() >= 1
        assert "本轮已选择的文件证据" in context
        assert "paper.txt" in context
        assert "Lyapunov optimization" in context


def test_context_bundle_exposes_quality_and_clickable_citations(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "methods.txt"
    source.write_text(
        ("Queue stability uses Lyapunov drift and freshness constraints in the scheduler. " * 16)
        + "\n\nThe appendix is unrelated.",
        encoding="utf-8",
    )

    with app.app_context():
        record = FileRecord(
            file_name="methods.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        FileService.parse_file(record.id)
        bundle = FileService.context_bundle_for_files([record.id], "Lyapunov freshness scheduler")
        public_file = db.session.get(FileRecord, record.id).public_dict()

        assert "[cite_1" in bundle["context"]
        assert bundle["citations"][0]["file_name"] == "methods.txt"
        assert bundle["citations"][0]["snippet"]
        assert bundle["quality"][0]["quality_level"] == "good"
        assert public_file["quality"]["chunk_count"] >= 1


def test_sparse_pdf_quality_marks_possible_ocr_need(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "scan.pdf"
    source.write_bytes(b"%PDF placeholder")

    with app.app_context():
        record = FileRecord(
            file_name="scan.pdf",
            file_type="pdf",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
            preview_text="Short OCR-less text",
        )
        db.session.add(record)
        db.session.commit()
        db.session.add(
            FileChunk(
                file_id=record.id,
                chunk_index=0,
                content="Short OCR-less text",
                token_estimate=5,
                source_label="scan.pdf chunk 1",
                meta={"parser": "pymupdf"},
            )
        )
        db.session.commit()

        quality = FileQualityService.quality_for_file(record)

        assert quality["quality_level"] == "partial"
        assert quality["likely_scanned"] is True
        assert quality["warnings"]


def test_pdf_page_extraction_stores_page_labels_and_chunk_preview(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    source = tmp_path / "paper.pdf"
    source.write_bytes(b"%PDF placeholder")

    def fake_pdf_result(_path):
        return ExtractionResult(
            text="## Page 1\nOpening context\n\n## Page 2\nLyapunov queue stability evidence",
            parser="pymupdf-page-text",
            pages=[
                ExtractedPage(page_number=1, text="Opening context", parser="pymupdf"),
                ExtractedPage(page_number=2, text="Lyapunov queue stability evidence", parser="pymupdf"),
            ],
            page_count=2,
        )

    monkeypatch.setattr(FileService, "_read_pdf_result", fake_pdf_result)

    with app.app_context():
        record = FileRecord(
            file_name="paper.txt",
            file_type="pdf",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        parsed = FileService.parse_file(record.id)
        page_two_chunk = FileChunk.query.filter_by(file_id=record.id, page_start=2).first()
        preview = FileService.preview_chunk(page_two_chunk.id)
        bundle = FileService.context_bundle_for_files([record.id], "Lyapunov queue")

        assert parsed.parsed_status == "done"
        assert page_two_chunk is not None
        assert page_two_chunk.page_end == 2
        assert preview["chunk"]["location_label"] == "p. 2"
        assert "Lyapunov queue stability" in preview["content"]
        assert bundle["citations"][0]["page_start"] == 2


def test_pdf_merge_uses_best_page_from_multiple_extractors():
    sparse = ExtractionResult(
        text="",
        parser="pymupdf-page-text",
        pages=[
            ExtractedPage(page_number=1, text="A", parser="pymupdf"),
            ExtractedPage(page_number=2, text="short", parser="pymupdf"),
        ],
        page_count=2,
    )
    rich = ExtractionResult(
        text="",
        parser="pdfplumber-text-tables",
        pages=[
            ExtractedPage(page_number=1, text="A much richer abstract with methods and results.", parser="pdfplumber"),
            ExtractedPage(page_number=2, text="short", parser="pdfplumber"),
        ],
        page_count=2,
    )

    merged = FileService._merge_pdf_extraction_results([sparse, rich])

    assert "A much richer abstract" in merged.text
    assert merged.pages[0].parser == "pdfplumber"
    assert merged.page_count == 2


def test_sparse_pdf_pages_are_ocr_completed(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    source = tmp_path / "scan.pdf"
    source.write_bytes(b"%PDF placeholder")

    def fake_pymupdf(_path, _errors):
        return ExtractionResult(
            text="## Page 1\nTiny",
            parser="pymupdf-page-text",
            pages=[ExtractedPage(page_number=1, text="Tiny", parser="pymupdf")],
            page_count=1,
        )

    def empty_result(_path, _errors):
        return ExtractionResult(text="", parser="empty")

    def fake_ocr(_path, page_numbers=None):
        return ExtractionResult(
            text="## Page 1\nOCR recovered " + ("important scanned evidence " * 40),
            parser="tesseract-ocr",
            pages=[
                ExtractedPage(
                    page_number=1,
                    text="OCR recovered " + ("important scanned evidence " * 40),
                    parser="tesseract-ocr",
                )
            ],
            page_count=1,
            ocr_used=True,
            ocr_available=True,
        )

    monkeypatch.setattr(FileService, "_read_pdf_pages_with_pymupdf", fake_pymupdf)
    monkeypatch.setattr(FileService, "_read_pdf_pages_with_pymupdf4llm", empty_result)
    monkeypatch.setattr(FileService, "_read_pdf_pages_with_pypdf", empty_result)
    monkeypatch.setattr(FileService, "_read_pdf_pages_with_pdfplumber", empty_result)
    monkeypatch.setattr(FileService, "_ocr_engine_available", lambda: True)
    monkeypatch.setattr(FileService, "_ocr_pdf_pages", fake_ocr)

    with app.app_context():
        result = FileService._read_pdf_result(source)

    assert result.ocr_used is True
    assert "[OCR补全文本]" in result.text
    assert "important scanned evidence" in result.text
    assert result.needs_ocr is False


def test_chunk_preview_api_returns_chunk_payload(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "note.txt"
    source.write_text("alpha beta gamma", encoding="utf-8")

    with app.app_context():
        record = FileRecord(
            file_name="note.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
            preview_text="alpha beta gamma",
        )
        db.session.add(record)
        db.session.commit()
        chunk = FileChunk(
            file_id=record.id,
            chunk_index=0,
            content="alpha beta gamma",
            token_estimate=4,
            source_label="note chunk 1",
            meta={"parser": "text"},
        )
        db.session.add(chunk)
        db.session.commit()
        chunk_id = chunk.id

    response = app.test_client().get(f"/api/v1/files/chunk?chunk_id={chunk_id}")
    payload = response.get_json()

    assert response.status_code == 200
    assert payload["success"] is True
    assert payload["data"]["chunk"]["chunk_id"] == chunk_id
    assert payload["data"]["content"] == "alpha beta gamma"


def test_raw_file_api_returns_original_upload_bytes(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "pixel.png"
    image_bytes = base64.b64decode(
        "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/p9sAAAAASUVORK5CYII="
    )
    source.write_bytes(image_bytes)

    with app.app_context():
        record = FileRecord(
            file_name="pixel.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="done",
        )
        db.session.add(record)
        db.session.commit()
        file_id = record.id

    response = app.test_client().get(f"/api/v1/files/raw?file_id={file_id}")

    assert response.status_code == 200
    assert response.content_type.startswith("image/png")
    assert response.data == image_bytes


def test_parse_file_sanitizes_surrogate_codepoints(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    source = tmp_path / "paper.txt"
    source.write_text("placeholder", encoding="utf-8")
    monkeypatch.setattr(FileService, "_extract_text", lambda _path, _file_type: "alpha \ud800 beta\x00 gamma")

    with app.app_context():
        record = FileRecord(
            file_name="paper.pdf",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        parsed = FileService.parse_file(record.id)
        chunk = FileChunk.query.filter_by(file_id=record.id).first()

        assert parsed.parsed_status == "done"
        assert "\ud800" not in parsed.preview_text
        assert "\x00" not in parsed.preview_text
        assert "\ufffd" in parsed.preview_text
        assert chunk is not None
        assert "\ud800" not in chunk.content


def test_parse_file_rolls_back_and_marks_failed_on_store_error(tmp_path, monkeypatch):
    app = make_app(tmp_path)
    source = tmp_path / "broken.txt"
    source.write_text("parseable text", encoding="utf-8")
    monkeypatch.setattr(FileService, "_store_extraction_chunks", lambda _record, _result: (_ for _ in ()).throw(ValueError("boom")))

    with app.app_context():
        record = FileRecord(
            file_name="broken.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()
        file_id = record.id

        with pytest.raises(ValueError, match="boom"):
            FileService.parse_file(file_id)

        refreshed = db.session.get(FileRecord, file_id)
        assert refreshed.parsed_status == "failed"


def test_parse_binary_attachment_creates_manifest_context(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "diagram.png"
    source.write_bytes(b"\x89PNG\r\n\x1a\n")

    with app.app_context():
        record = FileRecord(
            file_name="diagram.png",
            file_type="png",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        parsed = FileService.parse_file(record.id)
        context = FileService.context_for_files([record.id], "这张图是什么")

        assert parsed.parsed_status == "done"
        assert "上传附件清单" in parsed.preview_text
        assert "diagram.png" in context
        assert FileChunk.query.filter_by(file_id=record.id).count() >= 1


def test_parse_pptx_extracts_slide_text(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "slides.pptx"
    slide_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"
           xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">
      <p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>研究问题</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>
    </p:sld>
    """
    with zipfile.ZipFile(source, "w") as archive:
        archive.writestr("ppt/slides/slide1.xml", slide_xml)

    with app.app_context():
        record = FileRecord(
            file_name="slides.pptx",
            file_type="pptx",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        parsed = FileService.parse_file(record.id)

        assert parsed.parsed_status == "done"
        assert "Slide 1" in parsed.preview_text
        assert "研究问题" in parsed.preview_text


def test_attach_files_to_conversation_only_binds_unbound_files(tmp_path):
    app = make_app(tmp_path)
    source = tmp_path / "note.txt"
    source.write_text("file body", encoding="utf-8")

    with app.app_context():
        conversation = ConversationService.ensure_conversation(title="file attach")
        record = FileRecord(
            file_name="note.txt",
            file_type="txt",
            file_size=source.stat().st_size,
            file_path=str(source),
            parsed_status="pending",
        )
        db.session.add(record)
        db.session.commit()

        attached = FileService.attach_files_to_conversation([record.id], conversation.id)
        refreshed = db.session.get(FileRecord, record.id)

        assert attached == [record.id]
        assert refreshed.conversation_id == conversation.id
