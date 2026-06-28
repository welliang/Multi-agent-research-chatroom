import csv
import hashlib
import html
import json
import mimetypes
import os
import re
import shutil
import tarfile
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from xml.etree import ElementTree

from flask import current_app
from werkzeug.utils import secure_filename

from app.extensions import db
from app.models.db_models import FileChunk, FileRecord, new_id
from app.services.log_service import LogService


DEFAULT_FILE_CONTEXT_CHARS = 24000


@dataclass
class ExtractedPage:
    page_number: int
    text: str
    parser: str = ""


@dataclass
class ExtractionResult:
    text: str
    parser: str
    pages: list[ExtractedPage] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    needs_ocr: bool = False
    ocr_used: bool = False
    ocr_available: bool = False
    page_count: int | None = None

TEXT_FILE_TYPES = {
    "txt",
    "text",
    "log",
    "md",
    "markdown",
    "rst",
    "json",
    "jsonl",
    "ndjson",
    "yaml",
    "yml",
    "toml",
    "ini",
    "cfg",
    "conf",
    "xml",
    "html",
    "htm",
    "srt",
    "vtt",
    "bib",
    "tex",
    "sql",
    "py",
    "js",
    "jsx",
    "ts",
    "tsx",
    "css",
    "scss",
    "less",
    "sh",
    "bash",
    "zsh",
    "ps1",
    "bat",
    "c",
    "cc",
    "cpp",
    "cxx",
    "h",
    "hpp",
    "java",
    "go",
    "rs",
    "php",
    "rb",
    "swift",
    "kt",
    "kts",
    "scala",
    "r",
    "m",
    "jl",
    "lua",
    "pl",
    "dart",
    "vue",
    "svelte",
    "astro",
    "dockerfile",
    "svg",
    "fasta",
    "fa",
}

DOCX_LIKE_TYPES = {"docx", "docm", "dotx", "dotm"}
PPTX_LIKE_TYPES = {"pptx", "pptm", "potx", "potm", "ppsx", "ppsm"}
OPEN_DOCUMENT_TYPES = {"odt", "ods", "odp"}
CSV_TYPES = {"csv", "tsv"}
XLSX_TYPES = {"xlsx", "xlsm", "xltx", "xltm"}
IMAGE_FILE_TYPES = {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff"}
AUDIO_FILE_TYPES = {"mp3", "wav", "m4a", "aac", "flac", "ogg", "opus"}
VIDEO_FILE_TYPES = {"mp4", "mov", "mkv", "webm", "avi", "wmv", "flv", "mpg", "mpeg"}
ARCHIVE_FILE_TYPES = {"zip", "tar", "gz", "tgz", "7z", "rar"}
BINARY_DATA_FILE_TYPES = {
    "doc",
    "dot",
    "ppt",
    "pps",
    "pot",
    "xls",
    "xlsb",
    "mobi",
    "pages",
    "numbers",
    "key",
    "parquet",
    "feather",
    "npy",
    "npz",
    "mat",
    "h5",
    "hdf5",
    "pkl",
    "pickle",
    "sqlite",
    "db",
    "sav",
    "dta",
    "sas7bdat",
}


class FileService:
    @staticmethod
    def save_upload(file_storage, conversation_id=None, workspace_id=None):
        original_name = file_storage.filename or "upload"
        suffix = Path(original_name).suffix.lower()
        if suffix not in current_app.config["ALLOWED_FILE_TYPES"]:
            raise ValueError("FILE_TYPE_NOT_SUPPORTED")
        safe_name = secure_filename(original_name) or f"upload{suffix}"
        stored_name = f"{new_id('upload')}_{safe_name}"
        target = Path(current_app.config["UPLOAD_DIR"]) / stored_name
        file_storage.save(target)
        file_size = target.stat().st_size
        record = FileRecord(
            conversation_id=conversation_id,
            workspace_id=workspace_id,
            file_name=original_name,
            file_type=suffix.lstrip("."),
            file_size=file_size,
            file_path=str(target),
            parsed_status="pending",
            hash_value=FileService._hash_file(target),
        )
        db.session.add(record)
        db.session.commit()
        LogService.log_tool("file_upload", {"file_name": original_name}, f"上传 {file_size} 字节", conversation_id=conversation_id)
        return record

    @staticmethod
    def _hash_file(path: Path, chunk_size: int = 1024 * 1024) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for block in iter(lambda: handle.read(chunk_size), b""):
                digest.update(block)
        return digest.hexdigest()

    @staticmethod
    def parse_file(file_id):
        record = db.get_or_404(FileRecord, file_id)
        path = Path(record.file_path)
        try:
            extraction = FileService._sanitize_extraction_result(FileService._extract_text_result(path, record.file_type))
            text = extraction.text
            if not text.strip():
                text = FileService._attachment_manifest(path, record.file_type, "本地解析器没有提取到可用文本，已保留为附件清单。")
            if not extraction.text.strip():
                extraction = ExtractionResult(
                    text=text,
                    parser=FileService._parser_name(record.file_type),
                    warnings=["Local parser returned no usable text."],
                )
            max_chars = current_app.config["MAX_CONTEXT_CHARS"]
            record.preview_text = text[:max_chars]
            record.summary = FileService._summarize_text(text)
            record.parsed_status = "done"
            FileService._store_extraction_chunks(record, extraction)
            db.session.commit()
            LogService.log_tool("file_parse", {"file_id": file_id}, record.summary, conversation_id=record.conversation_id)
        except Exception as error:
            conversation_id = record.conversation_id
            db.session.rollback()
            failed_record = db.session.get(FileRecord, file_id)
            if failed_record:
                failed_record.parsed_status = "failed"
                db.session.commit()
            LogService.log_tool("file_parse", {"file_id": file_id}, "", "error", conversation_id, error_code="FILE_PARSE_FAILED", error_message=str(error))
            raise
        return record

    @staticmethod
    def preview(file_id, start_line=1, end_line=120):
        record = db.get_or_404(FileRecord, file_id)
        if record.parsed_status != "done":
            FileService.parse_file(file_id)
            record = db.get_or_404(FileRecord, file_id)
        lines = (record.preview_text or "").splitlines()
        start = max(0, int(start_line) - 1)
        end = min(len(lines), int(end_line))
        return {
            "file": record.public_dict(),
            "content": "\n".join(lines[start:end]),
            "total_lines": len(lines),
        }

    @staticmethod
    def preview_chunk(chunk_id):
        from app.services.file_quality_service import FileQualityService

        chunk = db.get_or_404(FileChunk, chunk_id)
        record = db.get_or_404(FileRecord, chunk.file_id)
        chunk_dict = chunk.public_dict()
        chunk_dict["location_label"] = FileQualityService.location_label(chunk)
        content = chunk.content or ""
        return {
            "file": record.public_dict(),
            "chunk": chunk_dict,
            "content": content,
            "total_lines": len(content.splitlines()),
            "title": f"{record.file_name} · {chunk_dict['location_label']}",
        }

    @staticmethod
    def quality(file_id):
        from app.services.file_quality_service import FileQualityService

        record = db.get_or_404(FileRecord, file_id)
        return FileQualityService.quality_for_file(record)

    @staticmethod
    def list_files(conversation_id=None):
        query = FileRecord.query
        if conversation_id:
            query = query.filter_by(conversation_id=conversation_id)
        return [row.public_dict() for row in query.order_by(FileRecord.created_at.desc()).limit(100).all()]

    @staticmethod
    def attach_files_to_conversation(file_ids, conversation_id):
        if not file_ids or not conversation_id:
            return []
        rows = FileRecord.query.filter(FileRecord.id.in_(file_ids)).all()
        attached = []
        for row in rows:
            if row.conversation_id:
                continue
            row.conversation_id = conversation_id
            FileChunk.query.filter_by(file_id=row.id, conversation_id=None).update(
                {"conversation_id": conversation_id},
                synchronize_session=False,
            )
            attached.append(row.id)
        if attached:
            db.session.commit()
        return attached

    @staticmethod
    def context_for_files(file_ids, query_text="", max_chars=None):
        return FileService.context_bundle_for_files(file_ids, query_text, max_chars=max_chars).get("context", "")

    @staticmethod
    def context_bundle_for_files(file_ids, query_text="", max_chars=None):
        from app.services.file_quality_service import FileQualityService

        if not file_ids:
            return {"context": "", "citations": [], "quality": []}
        rows = FileRecord.query.filter(FileRecord.id.in_(file_ids)).all()
        if not rows:
            return {"context": "", "citations": [], "quality": []}

        row_by_id = {row.id: row for row in rows}
        ordered_rows = [row_by_id[file_id] for file_id in file_ids if file_id in row_by_id]
        max_chars = int(max_chars or current_app.config.get("MAX_FILE_CONTEXT_CHARS", DEFAULT_FILE_CONTEXT_CHARS))
        manifest_lines = [
            "本轮已选择的文件证据如下。优先引用这些材料；如果材料中没有答案，请明确说明未在上传文件中找到。"
        ]
        candidate_chunks = []
        quality_rows = []

        for row in ordered_rows:
            if row.parsed_status != "done":
                try:
                    FileService.parse_file(row.id)
                except Exception:
                    refreshed = db.session.get(FileRecord, row.id) or row
                    quality = FileQualityService.quality_for_file(refreshed)
                    quality_rows.append(quality)
                    manifest_lines.append(f"- {row.file_name}: parse failed; quality={quality['quality_level']}.")
                    continue
                row = db.session.get(FileRecord, row.id) or row

            chunks = FileChunk.query.filter_by(file_id=row.id).order_by(FileChunk.chunk_index.asc()).all()
            if not chunks and row.preview_text:
                FileService._store_chunks(row, row.preview_text)
                db.session.commit()
                chunks = FileChunk.query.filter_by(file_id=row.id).order_by(FileChunk.chunk_index.asc()).all()

            quality = FileQualityService.quality_for_file(row, chunks)
            quality_rows.append(quality)
            warning_text = f" Warnings: {'; '.join(quality['warnings'])}" if quality.get("warnings") else ""
            manifest_lines.append(
                f"- {row.file_name}: {row.file_type.upper()}, {row.file_size} bytes, "
                f"{len(chunks)} chunks, quality={quality['quality_level']}. Summary: {row.summary or 'none'}.{warning_text}"
            )
            for chunk in chunks:
                candidate_chunks.append((row, chunk))

        header = "\n".join(manifest_lines).strip()
        budget = max(1200, max_chars - len(header) - 64)
        ranked_chunks = FileService._rank_chunks(candidate_chunks, query_text)
        selected_blocks = []
        citations = []
        used = 0
        for row, chunk, score in ranked_chunks:
            if used >= budget or len(citations) >= 8:
                break
            chunk_text = (chunk.content or "").strip()
            if not chunk_text:
                continue
            citation = FileQualityService.citation_for_chunk(row, chunk, score, len(citations) + 1)
            block_header = (
                f"[{citation['citation_id']} | {citation['file_name']} | "
                f"{citation['location_label']} | relevance={score:.2f}]"
            )
            block = f"{block_header}\n{chunk_text}"
            if selected_blocks and used + len(block) > budget:
                remaining = max(0, budget - used - len(block_header) - 8)
                if remaining < 500:
                    continue
                block = f"{block_header}\n{chunk_text[:remaining]}..."
            selected_blocks.append(block)
            citations.append(citation)
            used += len(block)

        context = header
        if selected_blocks:
            context = f"{header}\n\n相关文件片段（请在回答中优先依据这些引用编号核对事实）：\n" + "\n\n".join(selected_blocks)
        return {"context": context, "citations": citations, "quality": quality_rows}

    @staticmethod
    def _extract_text_result(path: Path, file_type: str) -> ExtractionResult:
        normalized_type = (file_type or path.suffix.lstrip(".")).lower()
        if normalized_type == "pdf":
            return FileService._read_pdf_result(path)
        text = FileService._extract_text(path, normalized_type)
        return ExtractionResult(text=text, parser=FileService._parser_name(normalized_type))

    @staticmethod
    def _sanitize_extraction_result(result: ExtractionResult) -> ExtractionResult:
        pages = [
            ExtractedPage(
                page_number=page.page_number,
                text=FileService._sanitize_extracted_text(page.text),
                parser=page.parser,
            )
            for page in result.pages
        ]
        return ExtractionResult(
            text=FileService._sanitize_extracted_text(result.text),
            parser=result.parser,
            pages=pages,
            warnings=list(result.warnings or []),
            needs_ocr=bool(result.needs_ocr),
            ocr_used=bool(result.ocr_used),
            ocr_available=bool(result.ocr_available),
            page_count=result.page_count,
        )

    @staticmethod
    def _extract_text(path: Path, file_type: str) -> str:
        normalized_type = (file_type or path.suffix.lstrip(".")).lower()
        if normalized_type == "pdf":
            return FileService._read_pdf(path)
        if normalized_type in DOCX_LIKE_TYPES:
            return FileService._read_docx_like(path)
        if normalized_type in PPTX_LIKE_TYPES:
            return FileService._read_pptx_like(path)
        if normalized_type in OPEN_DOCUMENT_TYPES:
            return FileService._read_open_document(path)
        if normalized_type == "rtf":
            return FileService._read_rtf(path)
        if normalized_type == "epub":
            return FileService._read_epub(path)
        if normalized_type == "ipynb":
            return FileService._read_ipynb(path)
        if normalized_type in CSV_TYPES:
            return FileService._read_csv(path, delimiter="\t" if normalized_type == "tsv" else None)
        if normalized_type in XLSX_TYPES:
            return FileService._read_xlsx(path)
        if normalized_type in TEXT_FILE_TYPES:
            return FileService._read_text(path)
        if normalized_type in ARCHIVE_FILE_TYPES:
            return FileService._archive_manifest(path, normalized_type)
        if (
            normalized_type in IMAGE_FILE_TYPES
            or normalized_type in AUDIO_FILE_TYPES
            or normalized_type in VIDEO_FILE_TYPES
            or normalized_type in BINARY_DATA_FILE_TYPES
        ):
            return FileService._attachment_manifest(path, normalized_type)
        return FileService._read_text(path)

    @staticmethod
    def _read_text(path: Path) -> str:
        for encoding in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
            try:
                return path.read_text(encoding=encoding)
            except UnicodeDecodeError:
                continue
        return path.read_text(errors="replace")

    @staticmethod
    def _read_docx_like(path: Path) -> str:
        try:
            from docx import Document

            doc = Document(str(path))
            lines = [paragraph.text for paragraph in doc.paragraphs if paragraph.text]
            for table_index, table in enumerate(doc.tables[:12], start=1):
                lines.append(f"# Table {table_index}")
                for row in table.rows[:80]:
                    lines.append("\t".join(cell.text.strip() for cell in row.cells))
            if "\n".join(lines).strip():
                return "\n".join(lines)
        except Exception:
            pass
        return FileService._zip_xml_text(path, ("word/document.xml", "word/header", "word/footer"))

    @staticmethod
    def _read_pptx_like(path: Path) -> str:
        with zipfile.ZipFile(path) as archive:
            slide_names = [
                name
                for name in archive.namelist()
                if re.fullmatch(r"ppt/slides/slide\d+\.xml", name)
            ]
            slide_names.sort(key=lambda name: int(re.search(r"slide(\d+)\.xml", name).group(1)))
            lines = []
            for index, name in enumerate(slide_names[:120], start=1):
                slide_text = FileService._xml_bytes_to_text(archive.read(name))
                if slide_text:
                    lines.append(f"# Slide {index}\n{slide_text}")
            return "\n\n".join(lines) or FileService._attachment_manifest(path, path.suffix.lstrip("."), "演示文稿没有抽取到可用文本。")

    @staticmethod
    def _read_open_document(path: Path) -> str:
        return FileService._zip_xml_text(path, ("content.xml",)) or FileService._attachment_manifest(
            path,
            path.suffix.lstrip("."),
            "OpenDocument 文件没有抽取到可用文本。",
        )

    @staticmethod
    def _read_epub(path: Path) -> str:
        with zipfile.ZipFile(path) as archive:
            names = [
                name
                for name in archive.namelist()
                if name.lower().endswith((".xhtml", ".html", ".htm"))
                and not name.lower().startswith(("meta-inf/", "__macosx/"))
            ]
            lines = []
            for name in names[:80]:
                text = FileService._html_to_text(FileService._decode_bytes(archive.read(name)))
                if text:
                    lines.append(f"# {Path(name).name}\n{text}")
            return "\n\n".join(lines) or FileService._attachment_manifest(path, "epub", "EPUB 没有抽取到可用文本。")

    @staticmethod
    def _read_ipynb(path: Path) -> str:
        notebook = json.loads(FileService._read_text(path))
        lines = []
        for index, cell in enumerate(notebook.get("cells", [])[:120], start=1):
            cell_type = cell.get("cell_type", "cell")
            source = cell.get("source", "")
            if isinstance(source, list):
                source = "".join(source)
            source = str(source).strip()
            if source:
                lines.append(f"# Cell {index} ({cell_type})\n{source}")
        return "\n\n".join(lines) or FileService._attachment_manifest(path, "ipynb", "Notebook 没有抽取到可用文本。")

    @staticmethod
    def _read_rtf(path: Path) -> str:
        raw = FileService._read_text(path)
        raw = re.sub(r"\\'([0-9a-fA-F]{2})", lambda match: bytes.fromhex(match.group(1)).decode("latin-1", errors="replace"), raw)
        raw = re.sub(r"\\par[d]?", "\n", raw)
        raw = re.sub(r"\\tab", "\t", raw)
        raw = re.sub(r"\\[a-zA-Z]+-?\d* ?", "", raw)
        raw = raw.replace("{", "").replace("}", "")
        return re.sub(r"\n{3,}", "\n\n", html.unescape(raw)).strip()

    @staticmethod
    def _zip_xml_text(path: Path, prefixes: tuple[str, ...]) -> str:
        with zipfile.ZipFile(path) as archive:
            lines = []
            for name in archive.namelist():
                if not name.lower().endswith(".xml"):
                    continue
                if not any(name.startswith(prefix) for prefix in prefixes):
                    continue
                text = FileService._xml_bytes_to_text(archive.read(name))
                if text:
                    lines.append(text)
            return "\n\n".join(lines)

    @staticmethod
    def _xml_bytes_to_text(raw: bytes) -> str:
        try:
            root = ElementTree.fromstring(raw)
        except ElementTree.ParseError:
            return FileService._html_to_text(FileService._decode_bytes(raw))
        parts = []
        for element in root.iter():
            if element.text and element.text.strip():
                parts.append(element.text.strip())
            if element.tail and element.tail.strip():
                parts.append(element.tail.strip())
        text = html.unescape("\n".join(parts))
        text = re.sub(r"[ \t]{2,}", " ", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()

    @staticmethod
    def _html_to_text(text: str) -> str:
        text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", "\n", text)
        text = re.sub(r"(?i)<br\s*/?>", "\n", text)
        text = re.sub(r"(?i)</(p|div|section|article|li|h[1-6]|tr|table)>", "\n", text)
        text = re.sub(r"<[^>]+>", " ", text)
        text = html.unescape(text)
        text = re.sub(r"[ \t]{2,}", " ", text)
        return re.sub(r"\n{3,}", "\n\n", text).strip()

    @staticmethod
    def _decode_bytes(raw: bytes) -> str:
        for encoding in ("utf-8", "utf-8-sig", "gb18030", "latin-1"):
            try:
                return raw.decode(encoding)
            except UnicodeDecodeError:
                continue
        return raw.decode(errors="replace")

    @staticmethod
    def _read_pdf_result(path: Path) -> ExtractionResult:
        errors = []
        # Run all extractors and merge best-per-page for maximum coverage/quality.
        extraction_results = [
            FileService._read_pdf_pages_with_pymupdf(path, errors),
            FileService._read_pdf_pages_with_pymupdf4llm(path, errors),
            FileService._read_pdf_pages_with_pypdf(path, errors),
            FileService._read_pdf_pages_with_pdfplumber(path, errors),
        ]
        merged_result = FileService._merge_pdf_extraction_results(extraction_results)
        if merged_result.text.strip():
            sparse_pages = FileService._sparse_pdf_page_numbers(merged_result.pages, merged_result.page_count)
            if sparse_pages and FileService._ocr_engine_available():
                ocr_result = FileService._ocr_pdf_pages(path, page_numbers=sparse_pages)
                if ocr_result.text.strip():
                    merged_result = FileService._merge_pdf_with_ocr_result(merged_result, ocr_result)
            merged_result.warnings.extend(error for error in errors if error not in merged_result.warnings)
            return merged_result

        ocr_result = FileService._ocr_pdf_pages(path)
        if ocr_result.text.strip():
            ocr_result.warnings.extend(errors)
            return ocr_result

        ocr_available = FileService._ocr_engine_available()
        ocr_note = "OCR engine is available but did not return text." if ocr_available else "OCR engine is not installed or not available on PATH."
        manifest = FileService._attachment_manifest(
            path,
            "pdf",
            "No embedded PDF text was extracted. The file may be scanned, protected, image-heavy, or damaged. "
            + ocr_note
            + (f" Extractor errors: {' | '.join(errors)}" if errors else ""),
        )
        return ExtractionResult(
            text=manifest,
            parser="pdf-attachment-manifest",
            warnings=["No embedded PDF text was extracted.", *errors],
            needs_ocr=True,
            ocr_available=ocr_available,
        )

    @staticmethod
    def _read_pdf_pages_with_pymupdf(path: Path, errors: list[str]) -> ExtractionResult:
        try:
            import pymupdf

            doc = pymupdf.open(str(path))
            try:
                page_count = len(doc)
                pages = [
                    ExtractedPage(page_number=index + 1, text=page.get_text("text") or "", parser="pymupdf")
                    for index, page in enumerate(doc)
                ]
            finally:
                doc.close()
            return FileService._pdf_result_from_pages("pymupdf-page-text", pages, page_count)
        except Exception as error:
            errors.append(f"pymupdf: {error}")
            return ExtractionResult(text="", parser="pymupdf-page-text")

    @staticmethod
    def _read_pdf_pages_with_pymupdf4llm(path: Path, errors: list[str]) -> ExtractionResult:
        try:
            import pymupdf
            import pymupdf4llm

            page_count = None
            try:
                doc = pymupdf.open(str(path))
                try:
                    page_count = len(doc)
                finally:
                    doc.close()
            except Exception:
                page_count = None

            page_chunks = pymupdf4llm.to_markdown(str(path), page_chunks=True)
            pages = []
            if isinstance(page_chunks, list):
                for index, chunk in enumerate(page_chunks):
                    if isinstance(chunk, dict):
                        metadata = chunk.get("metadata") or {}
                        page_number = (
                            metadata.get("page")
                            or metadata.get("page_number")
                            or chunk.get("page")
                            or chunk.get("page_number")
                            or index + 1
                        )
                        text = chunk.get("text") or chunk.get("markdown") or ""
                    else:
                        page_number = index + 1
                        text = str(chunk or "")
                    try:
                        page_number = int(page_number)
                    except (TypeError, ValueError):
                        page_number = index + 1
                    if page_number <= 0:
                        page_number = index + 1
                    pages.append(ExtractedPage(page_number=page_number, text=text, parser="pymupdf4llm"))
            else:
                text = pymupdf4llm.to_markdown(str(path), page_chunks=False)
                pages = [ExtractedPage(page_number=1, text=text or "", parser="pymupdf4llm")]

            return FileService._pdf_result_from_pages("pymupdf4llm-markdown", pages, page_count or len(pages))
        except Exception as error:
            errors.append(f"pymupdf4llm: {error}")
            return ExtractionResult(text="", parser="pymupdf4llm-markdown")

    @staticmethod
    def _read_pdf_pages_with_pypdf(path: Path, errors: list[str]) -> ExtractionResult:
        try:
            from pypdf import PdfReader

            reader = PdfReader(str(path))
            pages = [
                ExtractedPage(page_number=index + 1, text=page.extract_text() or "", parser="pypdf")
                for index, page in enumerate(reader.pages)
            ]
            return FileService._pdf_result_from_pages("pypdf-page-text", pages, len(reader.pages))
        except Exception as error:
            errors.append(f"pypdf: {error}")
            return ExtractionResult(text="", parser="pypdf-page-text")

    @staticmethod
    def _read_pdf_pages_with_pdfplumber(path: Path, errors: list[str]) -> ExtractionResult:
        try:
            import pdfplumber
        except Exception as error:
            errors.append(f"pdfplumber: unavailable ({error})")
            return ExtractionResult(text="", parser="pdfplumber-text-tables")

        try:
            pages = []
            with pdfplumber.open(str(path)) as pdf:
                page_count = len(pdf.pages)
                for index, page in enumerate(pdf.pages, start=1):
                    text_parts = [page.extract_text(x_tolerance=1, y_tolerance=3) or ""]
                    table_lines = []
                    try:
                        for table_index, table in enumerate(page.extract_tables() or [], start=1):
                            table_lines.append(f"Table {table_index}")
                            for row in table[:80]:
                                table_lines.append("\t".join("" if cell is None else str(cell).strip() for cell in row))
                    except Exception as table_error:
                        errors.append(f"pdfplumber table page {index}: {table_error}")
                    if table_lines:
                        text_parts.append("\n".join(table_lines))
                    pages.append(ExtractedPage(page_number=index, text="\n\n".join(part for part in text_parts if part.strip()), parser="pdfplumber"))
            return FileService._pdf_result_from_pages("pdfplumber-text-tables", pages, page_count)
        except Exception as error:
            errors.append(f"pdfplumber: {error}")
            return ExtractionResult(text="", parser="pdfplumber-text-tables")

    @staticmethod
    def _merge_pdf_extraction_results(results: list[ExtractionResult]) -> ExtractionResult:
        usable_results = [result for result in results if result and result.pages]
        if not usable_results:
            return ExtractionResult(text="", parser="pdf-merged")

        page_count = max((result.page_count or len(result.pages) for result in usable_results), default=0)
        page_candidates: dict[int, list[ExtractedPage]] = {}
        parser_names = []
        warnings = []
        ocr_available = False
        for result in usable_results:
            if result.parser and result.parser not in parser_names:
                parser_names.append(result.parser)
            ocr_available = ocr_available or bool(result.ocr_available)
            for warning in result.warnings or []:
                if warning not in warnings:
                    warnings.append(warning)
            for page in result.pages:
                if page.page_number <= 0:
                    continue
                page_candidates.setdefault(page.page_number, []).append(page)

        merged_pages = []
        for page_number in range(1, max(page_count, max(page_candidates.keys(), default=0)) + 1):
            candidates = page_candidates.get(page_number, [])
            if not candidates:
                merged_pages.append(ExtractedPage(page_number=page_number, text="", parser="pdf-merged"))
                continue
            best = max(candidates, key=lambda page: FileService._pdf_page_text_score(page.text))
            merged_pages.append(ExtractedPage(page_number=page_number, text=best.text, parser=best.parser))

        parser = "pdf-merged:" + ",".join(parser_names)
        merged_text = FileService._format_pdf_pages(merged_pages)
        needs_ocr = FileService._pdf_text_is_sparse(merged_pages, page_count)
        if needs_ocr and "PDF text extraction is sparse; OCR may improve this file." not in warnings:
            warnings.append("PDF text extraction is sparse; OCR may improve this file.")
        return ExtractionResult(
            text=merged_text,
            parser=parser,
            pages=merged_pages,
            warnings=warnings,
            needs_ocr=needs_ocr,
            ocr_available=ocr_available or FileService._ocr_engine_available(),
            page_count=page_count or len(merged_pages),
        )

    @staticmethod
    def _pdf_result_from_pages(parser: str, pages: list[ExtractedPage], page_count: int | None) -> ExtractionResult:
        text = FileService._format_pdf_pages(pages)
        needs_ocr = FileService._pdf_text_is_sparse(pages, page_count) if text.strip() else True
        warnings = ["PDF text extraction is sparse; OCR may improve this file."] if needs_ocr and text.strip() else []
        return ExtractionResult(
            text=text,
            parser=parser,
            pages=pages,
            warnings=warnings,
            needs_ocr=needs_ocr,
            ocr_available=FileService._ocr_engine_available(),
            page_count=page_count,
        )

    @staticmethod
    def _pdf_page_text_score(text: str) -> float:
        normalized = (text or "").strip()
        if not normalized:
            return 0.0
        replacement_penalty = normalized.count("\ufffd") * 8
        whitespace_penalty = max(0, normalized.count("\n\n\n") - 2) * 10
        table_bonus = min(normalized.count("\t"), 80) * 1.5
        line_bonus = min(len([line for line in normalized.splitlines() if line.strip()]), 120) * 2
        return max(0.0, len(normalized) + table_bonus + line_bonus - replacement_penalty - whitespace_penalty)

    @staticmethod
    def _format_pdf_pages(pages: list[ExtractedPage]) -> str:
        blocks = []
        for page in pages:
            text = (page.text or "").strip()
            if text:
                blocks.append(f"## Page {page.page_number}\n{text}")
        return "\n\n".join(blocks)

    @staticmethod
    def _pdf_text_is_sparse(pages: list[ExtractedPage], page_count: int | None = None) -> bool:
        count = page_count or len(pages)
        if count <= 0:
            return True
        text_chars = sum(len((page.text or "").strip()) for page in pages)
        return text_chars < max(600, min(count, 12) * 140)

    @staticmethod
    def _sparse_pdf_page_numbers(pages: list[ExtractedPage], page_count: int | None = None) -> list[int]:
        if not pages and not page_count:
            return []
        min_chars = int(current_app.config.get("PDF_OCR_MIN_CHARS_PER_PAGE", 140))
        pages_by_number = {page.page_number: page for page in pages if page.page_number > 0}
        count = page_count or max(pages_by_number.keys(), default=0)
        sparse = []
        for page_number in range(1, count + 1):
            text = (pages_by_number.get(page_number).text if pages_by_number.get(page_number) else "") or ""
            if len(text.strip()) < min_chars:
                sparse.append(page_number)
        return sparse

    @staticmethod
    def _merge_pdf_with_ocr_result(base_result: ExtractionResult, ocr_result: ExtractionResult) -> ExtractionResult:
        if not ocr_result.pages:
            return base_result
        ocr_pages = {page.page_number: page for page in ocr_result.pages}
        merged_pages = []
        ocr_used = False
        min_chars = int(current_app.config.get("PDF_OCR_MIN_CHARS_PER_PAGE", 140))
        for page in base_result.pages:
            ocr_page = ocr_pages.get(page.page_number)
            base_text = (page.text or "").strip()
            ocr_text = (ocr_page.text if ocr_page else "").strip()
            if not ocr_text:
                merged_pages.append(page)
                continue
            if len(base_text) < min_chars:
                merged_text = ocr_text if not base_text else f"{base_text}\n\n[OCR补全文本]\n{ocr_text}"
                merged_pages.append(ExtractedPage(page_number=page.page_number, text=merged_text, parser=f"{page.parser}+tesseract-ocr"))
                ocr_used = True
            else:
                merged_pages.append(page)

        known_pages = {page.page_number for page in merged_pages}
        for page_number, ocr_page in sorted(ocr_pages.items()):
            if page_number not in known_pages and (ocr_page.text or "").strip():
                merged_pages.append(ocr_page)
                ocr_used = True
        merged_pages.sort(key=lambda page: page.page_number)
        warnings = list(base_result.warnings or [])
        for warning in ocr_result.warnings or []:
            if warning not in warnings:
                warnings.append(warning)
        needs_ocr = FileService._pdf_text_is_sparse(merged_pages, base_result.page_count)
        return ExtractionResult(
            text=FileService._format_pdf_pages(merged_pages),
            parser=f"{base_result.parser}+ocr" if ocr_used else base_result.parser,
            pages=merged_pages,
            warnings=warnings,
            needs_ocr=needs_ocr,
            ocr_used=bool(base_result.ocr_used or ocr_used),
            ocr_available=base_result.ocr_available or ocr_result.ocr_available,
            page_count=base_result.page_count or ocr_result.page_count,
        )

    @staticmethod
    def _ocr_engine_available() -> bool:
        tesseract_cmd = FileService._tesseract_cmd()
        if not tesseract_cmd:
            return False
        try:
            import pytesseract
            from PIL import Image  # noqa: F401
        except Exception:
            return False
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
        return True

    @staticmethod
    def _tesseract_cmd() -> str | None:
        candidates = [
            os.getenv("TESSERACT_CMD"),
            shutil.which("tesseract"),
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            str(Path.home() / "AppData" / "Local" / "Programs" / "Tesseract-OCR" / "tesseract.exe"),
        ]
        for candidate in candidates:
            if candidate and Path(candidate).exists():
                return str(Path(candidate))
        return None

    @staticmethod
    def _tesseract_config() -> str:
        tessdata_dir = Path(current_app.config.get("DATA_DIR", "")) / "tessdata"
        if tessdata_dir.exists():
            os.environ["TESSDATA_PREFIX"] = str(tessdata_dir)
            return f"--tessdata-dir {tessdata_dir.as_posix()}"
        return ""

    @staticmethod
    def _ocr_pdf_pages(path: Path, page_numbers: list[int] | None = None) -> ExtractionResult:
        if not FileService._ocr_engine_available():
            return ExtractionResult(
                text="",
                parser="tesseract-ocr-unavailable",
                warnings=["Tesseract OCR, pytesseract, or Pillow is not available."],
                needs_ocr=True,
                ocr_available=False,
            )
        try:
            import pymupdf
            import pytesseract
            from PIL import Image
            pytesseract.pytesseract.tesseract_cmd = FileService._tesseract_cmd()
        except Exception as error:
            return ExtractionResult(
                text="",
                parser="tesseract-ocr-unavailable",
                warnings=[f"OCR imports failed: {error}"],
                needs_ocr=True,
                ocr_available=False,
            )

        max_pages = int(current_app.config.get("PDF_OCR_MAX_PAGES", 8))
        preferred_langs = current_app.config.get("PDF_OCR_LANGS", ("chi_sim+eng", "eng"))
        if isinstance(preferred_langs, str):
            preferred_langs = [item.strip() for item in preferred_langs.split(",") if item.strip()]

        target_pages = set(int(page_number) for page_number in (page_numbers or []) if int(page_number) > 0)
        render_scale = float(current_app.config.get("PDF_OCR_RENDER_SCALE", 2.0))
        pages = []
        warnings = []
        doc = pymupdf.open(str(path))
        try:
            page_count = len(doc)
            for index, page in enumerate(doc):
                page_number = index + 1
                if target_pages and page_number not in target_pages:
                    continue
                if len(pages) >= max_pages:
                    warnings.append(f"OCR limited to first {max_pages} pages.")
                    break
                pixmap = page.get_pixmap(matrix=pymupdf.Matrix(render_scale, render_scale), alpha=False)
                image = Image.frombytes("RGB", [pixmap.width, pixmap.height], pixmap.samples)
                page_text = ""
                last_error = None
                best_score = 0.0
                for lang in preferred_langs:
                    try:
                        candidate_text = pytesseract.image_to_string(image, lang=lang, config=FileService._tesseract_config()) or ""
                        candidate_score = FileService._ocr_text_score(candidate_text)
                        if candidate_score > best_score:
                            page_text = candidate_text
                            best_score = candidate_score
                    except Exception as error:
                        last_error = error
                if last_error and not page_text.strip():
                    warnings.append(f"OCR page {page_number} failed: {last_error}")
                pages.append(ExtractedPage(page_number=page_number, text=page_text, parser="tesseract-ocr"))
        finally:
            doc.close()

        text = FileService._format_pdf_pages(pages)
        return ExtractionResult(
            text=text,
            parser="tesseract-ocr",
            pages=pages,
            warnings=warnings,
            needs_ocr=not bool(text.strip()),
            ocr_used=bool(text.strip()),
            ocr_available=True,
            page_count=page_count if "page_count" in locals() else None,
        )

    @staticmethod
    def _ocr_text_score(text: str) -> float:
        normalized = re.sub(r"\s+", " ", text or "").strip()
        if not normalized:
            return 0.0
        informative_chars = len(re.findall(r"[A-Za-z0-9\u4e00-\u9fff]", normalized))
        punctuation_penalty = len(re.findall(r"[^\w\s\u4e00-\u9fff]", normalized)) * 0.5
        return max(0.0, informative_chars + min(len(normalized), 500) * 0.1 - punctuation_penalty)

    @staticmethod
    def _read_pdf(path: Path) -> str:
        return FileService._read_pdf_result(path).text

    @staticmethod
    def _sanitize_extracted_text(text: str) -> str:
        cleaned = re.sub(r"[\ud800-\udfff]", "\ufffd", text or "")
        return cleaned.replace("\x00", "")

    @staticmethod
    def _read_csv(path: Path, delimiter=None) -> str:
        text = FileService._read_text(path)
        sample = text[:4096]
        if delimiter == "\t":
            dialect = csv.excel_tab
        else:
            try:
                dialect = csv.Sniffer().sniff(sample) if sample.strip() else csv.excel
            except csv.Error:
                dialect = csv.excel
        rows = list(csv.reader(text.splitlines(), dialect))[:80]
        return "\n".join("\t".join(row) for row in rows)

    @staticmethod
    def _read_xlsx(path: Path) -> str:
        from openpyxl import load_workbook

        workbook = load_workbook(str(path), read_only=True, data_only=True)
        lines = []
        for sheet in workbook.worksheets[:3]:
            lines.append(f"# Sheet: {sheet.title}")
            for row in sheet.iter_rows(max_row=80, values_only=True):
                lines.append("\t".join("" if value is None else str(value) for value in row))
        workbook.close()
        return "\n".join(lines)

    @staticmethod
    def _archive_manifest(path: Path, file_type: str) -> str:
        try:
            if file_type == "zip":
                with zipfile.ZipFile(path) as archive:
                    entries = archive.infolist()
                    lines = [
                        FileService._attachment_manifest(path, file_type, f"压缩包包含 {len(entries)} 个条目。"),
                        "压缩包前 80 个条目：",
                    ]
                    for entry in entries[:80]:
                        suffix = Path(entry.filename).suffix.lower() or "目录"
                        lines.append(f"- {entry.filename} ({suffix}, {entry.file_size} 字节)")
                    return "\n".join(lines)
            if file_type in {"tar", "gz", "tgz"} and tarfile.is_tarfile(path):
                with tarfile.open(path) as archive:
                    entries = archive.getmembers()
                    lines = [
                        FileService._attachment_manifest(path, file_type, f"归档文件包含 {len(entries)} 个条目。"),
                        "归档前 80 个条目：",
                    ]
                    for entry in entries[:80]:
                        suffix = Path(entry.name).suffix.lower() or "目录"
                        lines.append(f"- {entry.name} ({suffix}, {entry.size} 字节)")
                    return "\n".join(lines)
        except Exception as error:
            return FileService._attachment_manifest(path, file_type, f"压缩包目录读取失败：{error}")
        return FileService._attachment_manifest(path, file_type, "当前版本已记录该归档文件，但尚未展开读取。")

    @staticmethod
    def _attachment_manifest(path: Path, file_type: str, note: str = "") -> str:
        size = path.stat().st_size if path.exists() else 0
        mime_type = mimetypes.guess_type(path.name)[0] or "application/octet-stream"
        category = FileService._file_category(file_type)
        lines = [
            "# 上传附件清单",
            f"- 文件名：{path.name}",
            f"- 类型：{file_type.upper()} / {mime_type}",
            f"- 分类：{category}",
            f"- 大小：{size} 字节",
            "- 本地处理：当前版本不会把此类文件标记为解析失败；会把附件清单写入会话上下文，供模型知道材料已上传。",
            "- 使用提示：如果厂商模型支持原生文件/图像/音频输入，后续可将原文件交给对应 Files API；否则需要先转码、OCR、ASR 或用专门工具读取。",
        ]
        if note:
            lines.append(f"- 备注：{note}")
        return "\n".join(lines)

    @staticmethod
    def _file_category(file_type: str) -> str:
        normalized = (file_type or "").lower()
        if normalized in IMAGE_FILE_TYPES:
            return "图像"
        if normalized in AUDIO_FILE_TYPES:
            return "音频"
        if normalized in VIDEO_FILE_TYPES:
            return "视频"
        if normalized in ARCHIVE_FILE_TYPES:
            return "压缩包/归档"
        if normalized in BINARY_DATA_FILE_TYPES:
            return "二进制文档或科研数据"
        if normalized in PPTX_LIKE_TYPES:
            return "演示文稿"
        if normalized in DOCX_LIKE_TYPES or normalized in OPEN_DOCUMENT_TYPES:
            return "办公文档"
        if normalized in CSV_TYPES or normalized in XLSX_TYPES:
            return "表格数据"
        return "文本或结构化数据"

    @staticmethod
    def _summarize_text(text: str) -> str:
        compact = " ".join(text.split())
        if not compact:
            return "文件已解析，但未提取到文本。"
        return compact[:280] + ("..." if len(compact) > 280 else "")

    @staticmethod
    def _store_extraction_chunks(record: FileRecord, result: ExtractionResult):
        pages_with_text = [page for page in result.pages if (page.text or "").strip()]
        if not pages_with_text:
            FileService._store_chunks(
                record,
                result.text,
                parser=result.parser,
                metadata=FileService._extraction_metadata(result),
            )
            return

        FileChunk.query.filter_by(file_id=record.id).delete(synchronize_session=False)
        chunk_size = int(current_app.config.get("FILE_CHUNK_CHARS", 2400))
        overlap = min(int(current_app.config.get("FILE_CHUNK_OVERLAP", 260)), max(0, chunk_size // 3))
        chunk_index = 0
        base_meta = FileService._extraction_metadata(result)
        for page in pages_with_text:
            page_chunk_index = 0
            for chunk in FileService._chunk_text(page.text, chunk_size, overlap):
                page_chunk_index += 1
                label = f"{record.file_name} · p. {page.page_number} · chunk {page_chunk_index}"
                db.session.add(
                    FileChunk(
                        file_id=record.id,
                        conversation_id=record.conversation_id,
                        chunk_index=chunk_index,
                        page_start=page.page_number,
                        page_end=page.page_number,
                        content=chunk,
                        token_estimate=max(1, len(chunk) // 4),
                        source_label=label,
                        meta={**base_meta, "page_number": page.page_number, "page_parser": page.parser or result.parser},
                    )
                )
                chunk_index += 1

    @staticmethod
    def _store_chunks(record: FileRecord, text: str, parser=None, metadata=None):
        FileChunk.query.filter_by(file_id=record.id).delete(synchronize_session=False)
        chunk_size = int(current_app.config.get("FILE_CHUNK_CHARS", 2400))
        overlap = min(int(current_app.config.get("FILE_CHUNK_OVERLAP", 260)), max(0, chunk_size // 3))
        for index, chunk in enumerate(FileService._chunk_text(text, chunk_size, overlap)):
            label = f"{record.file_name} · 片段 {index + 1}"
            db.session.add(
                FileChunk(
                    file_id=record.id,
                    conversation_id=record.conversation_id,
                    chunk_index=index,
                    content=chunk,
                    token_estimate=max(1, len(chunk) // 4),
                    source_label=label,
                    meta={**(metadata or {}), "parser": parser or FileService._parser_name(record.file_type)},
                )
            )

    @staticmethod
    def _extraction_metadata(result: ExtractionResult):
        return {
            "parser": result.parser,
            "needs_ocr": result.needs_ocr,
            "ocr_used": result.ocr_used,
            "ocr_available": result.ocr_available,
            "warnings": result.warnings or [],
            "page_count": result.page_count,
        }

    @staticmethod
    def _parser_name(file_type: str) -> str:
        normalized = (file_type or "").lower()
        if normalized == "pdf":
            return "pymupdf4llm/pymupdf/pypdf-or-manifest"
        if normalized in DOCX_LIKE_TYPES:
            return "python-docx/docx-xml"
        if normalized in PPTX_LIKE_TYPES:
            return "pptx-xml"
        if normalized in OPEN_DOCUMENT_TYPES:
            return "opendocument-xml"
        if normalized in ARCHIVE_FILE_TYPES:
            return "archive-manifest"
        if normalized in IMAGE_FILE_TYPES | AUDIO_FILE_TYPES | VIDEO_FILE_TYPES | BINARY_DATA_FILE_TYPES:
            return "attachment-manifest"
        return "text"

    @staticmethod
    def _chunk_text(text: str, chunk_size: int, overlap: int):
        normalized = re.sub(r"\n{3,}", "\n\n", text or "").strip()
        if not normalized:
            return []
        chunks = []
        cursor = 0
        while cursor < len(normalized):
            target_end = min(len(normalized), cursor + chunk_size)
            end = target_end
            if target_end < len(normalized):
                breakpoints = [
                    normalized.rfind("\n\n", cursor, target_end),
                    normalized.rfind("。", cursor, target_end),
                    normalized.rfind(". ", cursor, target_end),
                    normalized.rfind("\n", cursor, target_end),
                ]
                best = max(breakpoints)
                if best > cursor + chunk_size * 0.55:
                    end = best + 1
            chunk = normalized[cursor:end].strip()
            if chunk:
                chunks.append(chunk)
            if end >= len(normalized):
                break
            cursor = max(cursor + 1, end - overlap)
        return chunks

    @staticmethod
    def _rank_chunks(candidate_chunks, query_text: str):
        if not candidate_chunks:
            return []
        terms = FileService._query_terms(query_text)
        scored = []
        for row, chunk in candidate_chunks:
            content = (chunk.content or "").lower()
            score = 0.0
            for term in terms:
                score += content.count(term) * (2.0 if len(term) > 3 else 1.0)
            if chunk.chunk_index == 0:
                score += 0.35
            if row.file_name.lower() in (query_text or "").lower():
                score += 1.5
            scored.append((row, chunk, score))
        if all(score <= 0 for _row, _chunk, score in scored):
            return sorted(scored, key=lambda item: (item[0].created_at, -item[1].chunk_index), reverse=True)
        return sorted(scored, key=lambda item: (item[2], -item[1].chunk_index), reverse=True)

    @staticmethod
    def _query_terms(query_text: str):
        normalized = (query_text or "").lower()
        terms = set(re.findall(r"[a-z0-9_]{3,}", normalized))
        for sequence in re.findall(r"[\u4e00-\u9fff]{2,}", normalized):
            if len(sequence) <= 12:
                terms.add(sequence)
            for index in range(max(0, len(sequence) - 1)):
                terms.add(sequence[index : index + 2])
        stop_words = {
            "the",
            "and",
            "for",
            "with",
            "this",
            "that",
            "请你",
            "分析",
            "总结",
        }
        return [term for term in terms if term not in stop_words]
