import re

from app.models.db_models import FileChunk, FileRecord


class FileQualityService:
    MANIFEST_PARSERS = {"attachment-manifest", "archive-manifest", "pdf-attachment-manifest"}

    @staticmethod
    def quality_for_file(record: FileRecord, chunks=None):
        chunk_rows = chunks if chunks is not None else FileChunk.query.filter_by(file_id=record.id).order_by(FileChunk.chunk_index.asc()).all()
        parser = FileQualityService._parser_for(record, chunk_rows)
        chunk_count = len(chunk_rows)
        character_count = sum(len(chunk.content or "") for chunk in chunk_rows)
        token_estimate = sum(int(chunk.token_estimate or max(1, len(chunk.content or "") // 4)) for chunk in chunk_rows)
        page_values = [
            value
            for chunk in chunk_rows
            for value in (chunk.page_start, chunk.page_end)
            if isinstance(value, int) and value > 0
        ]
        metadata_rows = [chunk.meta or {} for chunk in chunk_rows]
        metadata_page_counts = [
            meta.get("page_count")
            for meta in metadata_rows
            if isinstance(meta.get("page_count"), int) and meta.get("page_count") > 0
        ]
        page_count = max(page_values) if page_values else (max(metadata_page_counts) if metadata_page_counts else None)
        has_page_labels = bool(page_values)
        normalized_type = (record.file_type or "").lower()
        parser_key = (parser or "").lower()
        warnings = []
        likely_scanned = False
        parser_warnings = []
        for metadata in metadata_rows:
            for warning in metadata.get("warnings") or []:
                if warning and warning not in parser_warnings:
                    parser_warnings.append(warning)
        needs_ocr = any(bool(metadata.get("needs_ocr")) for metadata in metadata_rows)
        ocr_available = any(bool(metadata.get("ocr_available")) for metadata in metadata_rows)
        ocr_used = any(bool(metadata.get("ocr_used")) for metadata in metadata_rows) or "ocr" in parser_key

        if record.parsed_status == "failed":
            quality_level = "failed"
            warnings.append("Parsing failed before usable text was saved.")
        elif record.parsed_status != "done":
            quality_level = "pending"
            warnings.append("File is uploaded but has not been parsed yet.")
        elif parser_key in FileQualityService.MANIFEST_PARSERS:
            quality_level = "partial"
            warnings.append("Only an attachment manifest is available; local extraction did not produce full text.")
            likely_scanned = normalized_type == "pdf"
        elif chunk_count == 0 or character_count == 0:
            quality_level = "poor"
            warnings.append("No searchable chunks were produced from this file.")
        elif normalized_type == "pdf" and (character_count < 1200 or needs_ocr):
            quality_level = "partial"
            likely_scanned = True
            warnings.append("PDF text extraction is sparse; this may be a scanned, protected, or image-heavy PDF.")
        elif character_count < 320:
            quality_level = "partial"
            warnings.append("Only a small amount of text was extracted from this file.")
        else:
            quality_level = "good"
        warnings.extend(warning for warning in parser_warnings if warning not in warnings)

        return {
            "file_id": record.id,
            "file_name": record.file_name,
            "file_type": record.file_type,
            "parsed_status": record.parsed_status,
            "parser": parser,
            "quality_level": quality_level,
            "chunk_count": chunk_count,
            "character_count": character_count,
            "token_estimate": token_estimate,
            "page_count": page_count,
            "has_page_labels": has_page_labels,
            "ocr_used": ocr_used,
            "ocr_available": ocr_available,
            "needs_ocr": needs_ocr or likely_scanned,
            "likely_scanned": likely_scanned,
            "preview_chars": len(record.preview_text or ""),
            "warnings": warnings,
        }

    @staticmethod
    def citation_for_chunk(record: FileRecord, chunk: FileChunk, score: float, citation_index: int):
        return {
            "citation_id": f"cite_{citation_index}",
            "file_id": record.id,
            "file_name": record.file_name,
            "file_type": record.file_type,
            "chunk_id": chunk.id,
            "chunk_index": chunk.chunk_index,
            "page_start": chunk.page_start,
            "page_end": chunk.page_end,
            "location_label": FileQualityService.location_label(chunk),
            "source_label": chunk.source_label or f"{record.file_name} chunk {chunk.chunk_index + 1}",
            "score": round(float(score or 0), 3),
            "snippet": FileQualityService.snippet(chunk.content),
        }

    @staticmethod
    def location_label(chunk: FileChunk):
        if chunk.page_start and chunk.page_end:
            if chunk.page_start == chunk.page_end:
                return f"p. {chunk.page_start}"
            return f"pp. {chunk.page_start}-{chunk.page_end}"
        if chunk.page_start:
            return f"p. {chunk.page_start}"
        return f"chunk {int(chunk.chunk_index or 0) + 1}"

    @staticmethod
    def snippet(text: str, limit: int = 220):
        compact = re.sub(r"\s+", " ", text or "").strip()
        if len(compact) <= limit:
            return compact
        return compact[: limit - 3].rstrip() + "..."

    @staticmethod
    def _parser_for(record: FileRecord, chunks):
        for chunk in chunks or []:
            metadata = chunk.meta or {}
            parser = metadata.get("parser")
            if parser:
                return parser
        normalized = (record.file_type or "").lower()
        if normalized == "pdf":
            return "pdf-text"
        if normalized in {"png", "jpg", "jpeg", "webp", "gif", "bmp", "tif", "tiff"}:
            return "attachment-manifest"
        if normalized in {"zip", "tar", "gz", "tgz", "7z", "rar"}:
            return "archive-manifest"
        return "text"
