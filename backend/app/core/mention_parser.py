import re
from dataclasses import dataclass, field


MENTION_MARKERS = ("艾特", "@", "＠")
ALL_MODEL_ALIASES = {"所有模型", "全部模型", "all", "all models"}


@dataclass
class MentionParseResult:
    clean_text: str
    target_model_ids: list[str] = field(default_factory=list)
    unknown_mentions: list[str] = field(default_factory=list)
    disabled_mentions: list[str] = field(default_factory=list)
    is_all_models: bool = False
    mentioned_aliases: list[str] = field(default_factory=list)
    parse_warnings: list[str] = field(default_factory=list)


class MentionParser:
    def parse(self, raw_text: str, model_list: list[dict], default_model_id: str | None):
        aliases = self._build_aliases(model_list)
        sorted_aliases = sorted(aliases.keys(), key=len, reverse=True)
        spans: list[tuple[int, int]] = []
        target_ids: list[str] = []
        unknown: list[str] = []
        disabled: list[str] = []
        mentioned_aliases: list[str] = []
        is_all = False

        for marker, start in self._find_markers(raw_text):
            alias_info = self._match_alias(raw_text[start + len(marker) :], sorted_aliases, aliases)
            if alias_info is None:
                token = self._read_unknown(raw_text[start + len(marker) :])
                if token:
                    unknown.append(token)
                    spans.append((start, start + len(marker) + len(token)))
                continue

            alias, model = alias_info
            end = start + len(marker) + len(alias)
            spans.append((start, end))
            mentioned_aliases.append(alias)

            if alias.lower() in ALL_MODEL_ALIASES:
                is_all = True
                continue

            if model["enabled"]:
                if model["model_id"] not in target_ids:
                    target_ids.append(model["model_id"])
            else:
                disabled.append(alias)

        if is_all:
            target_ids = [model["model_id"] for model in model_list if model.get("enabled")]

        if not target_ids and not unknown and not disabled and default_model_id:
            target_ids = [default_model_id]

        clean_text = self._remove_spans(raw_text, spans)
        return MentionParseResult(
            clean_text=clean_text,
            target_model_ids=target_ids,
            unknown_mentions=unknown,
            disabled_mentions=disabled,
            is_all_models=is_all,
            mentioned_aliases=mentioned_aliases,
            parse_warnings=[],
        )

    def _build_aliases(self, model_list: list[dict]):
        alias_map: dict[str, dict] = {}
        for model in model_list:
            names = {
                model.get("display_name", ""),
                model.get("provider", ""),
                model.get("model_name", ""),
                model.get("version_label", ""),
                *model.get("aliases", []),
            }
            for name in names:
                normalized = str(name).strip()
                if normalized:
                    alias_map[normalized.lower()] = model
                    alias_map[normalized] = model
        for alias in ALL_MODEL_ALIASES:
            alias_map[alias] = {"model_id": "__all__", "enabled": True}
            alias_map[alias.lower()] = {"model_id": "__all__", "enabled": True}
        return alias_map

    def _find_markers(self, raw_text: str):
        markers = []
        for marker in MENTION_MARKERS:
            for match in re.finditer(re.escape(marker), raw_text, flags=re.IGNORECASE):
                markers.append((marker, match.start()))
        return sorted(markers, key=lambda item: item[1])

    def _match_alias(self, text_after_marker: str, sorted_aliases: list[str], aliases: dict):
        stripped = text_after_marker.lstrip()
        leading_spaces = len(text_after_marker) - len(stripped)
        del leading_spaces
        lowered = stripped.lower()
        for alias in sorted_aliases:
            alias_lower = alias.lower()
            if lowered.startswith(alias_lower):
                return stripped[: len(alias_lower)], aliases[alias]
        return None

    def _read_unknown(self, text_after_marker: str) -> str:
        stripped = text_after_marker.lstrip()
        match = re.match(r"[\w\-\.\u4e00-\u9fff]+", stripped)
        return match.group(0) if match else ""

    def _remove_spans(self, raw_text: str, spans: list[tuple[int, int]]) -> str:
        if not spans:
            return raw_text.strip()
        result = []
        cursor = 0
        for start, end in sorted(spans):
            result.append(raw_text[cursor:start])
            cursor = end
        result.append(raw_text[cursor:])
        text = "".join(result)
        text = re.sub(r"^[，,、\s]+", "", text)
        text = re.sub(r"\s{2,}", " ", text)
        return text.strip()
