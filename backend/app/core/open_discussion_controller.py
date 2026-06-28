import json
import re
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True)
class SpeechProfile:
    depth: str
    label: str
    target_words: str
    min_turns_before_judge: int
    judge_interval: int
    recent_turn_count: int
    recent_turn_chars: int
    summary_chars: int


SPEECH_PROFILES = {
    "spark": SpeechProfile(
        depth="spark",
        label="点睛",
        target_words="300-600 字",
        min_turns_before_judge=4,
        judge_interval=3,
        recent_turn_count=5,
        recent_turn_chars=520,
        summary_chars=900,
    ),
    "deep": SpeechProfile(
        depth="deep",
        label="深谈",
        target_words="800-1500 字",
        min_turns_before_judge=6,
        judge_interval=4,
        recent_turn_count=5,
        recent_turn_chars=900,
        summary_chars=1400,
    ),
    "brainstorm": SpeechProfile(
        depth="brainstorm",
        label="头脑风暴",
        target_words="1800-3000 字",
        min_turns_before_judge=8,
        judge_interval=5,
        recent_turn_count=4,
        recent_turn_chars=1200,
        summary_chars=1800,
    ),
}

ROUND_LIMITS = {6, 12, 24, 40}


@dataclass
class DiscussionTurn:
    index: int
    model_id: str
    model_name: str
    content: str
    action: str
    novelty: float = 1.0

    def public_dict(self):
        return {
            "index": self.index,
            "model_id": self.model_id,
            "model_name": self.model_name,
            "action": self.action,
            "novelty": round(self.novelty, 3),
            "excerpt": compact_text(self.content, 220),
        }


@dataclass
class DiscussionState:
    topic: str
    speech_depth: str
    round_limit: int
    turns: list[DiscussionTurn] = field(default_factory=list)
    rolling_summary: str = ""
    claims: list[str] = field(default_factory=list)
    open_questions: list[str] = field(default_factory=list)
    disagreements: list[str] = field(default_factory=list)
    agent_stances: dict[str, str] = field(default_factory=dict)
    pair_cooldowns: dict[str, int] = field(default_factory=dict)
    stale_count: int = 0
    no_progress_count: int = 0
    escape_count: int = 0
    judge_decisions: list[dict[str, Any]] = field(default_factory=list)

    def public_dict(self):
        return {
            "speech_depth": self.speech_depth,
            "round_limit": self.round_limit,
            "turns": [turn.public_dict() for turn in self.turns[-8:]],
            "turn_count": len(self.turns),
            "rolling_summary": self.rolling_summary,
            "claims": self.claims[-8:],
            "open_questions": self.open_questions[-8:],
            "disagreements": self.disagreements[-8:],
            "agent_stances": self.agent_stances,
            "stale_count": self.stale_count,
            "no_progress_count": self.no_progress_count,
            "escape_count": self.escape_count,
            "judge_decisions": self.judge_decisions[-4:],
        }


class OpenDiscussionController:
    def __init__(self, topic: str, speech_depth="deep", round_limit=12):
        self.profile = normalize_speech_profile(speech_depth)
        self.round_limit = normalize_round_limit(round_limit)
        self.state = DiscussionState(topic=topic, speech_depth=self.profile.depth, round_limit=self.round_limit)

    def select_next_speaker(self, models):
        models = [model for model in models if model]
        if not models:
            return None, "无可用发言者"
        if len(models) == 1:
            return models[0], self._next_action(False)

        last_model_id = self.state.turns[-1].model_id if self.state.turns else ""
        scores = []
        for model in models:
            model_id = model.id
            score = 0.0
            if model_id == last_model_id:
                score -= 8.0
            score -= self._recent_speaker_count(model_id) * 1.6
            if model_id not in [turn.model_id for turn in self.state.turns[-3:]]:
                score += 3.5
            if self._would_bounce_pair(model_id):
                score -= 7.0
            score -= self.state.pair_cooldowns.get(self._pair_key(last_model_id, model_id), 0) * 2.2
            if self.state.stale_count >= 2 and model_id not in [turn.model_id for turn in self.state.turns[-2:]]:
                score += 5.0
            score += self._model_strength_score(model)
            scores.append((score, model))

        scores.sort(key=lambda item: (item[0], -self._recent_speaker_count(item[1].id)), reverse=True)
        selected = scores[0][1]
        action = self._next_action(self._would_bounce_pair(selected.id) or self.state.stale_count >= 2)
        return selected, action

    def build_turn_prompt(self, model, action: str):
        recent_turns = self._recent_turns_text()
        stance = self.state.agent_stances.get(model.id, "暂无固定立场，请根据黑板和最近发言形成新的有效推进。")
        return (
            "你正在参与一个多 Agent 开放科研讨论。不要引入虚构人设；你只代表本次模型输出。\n"
            f"发言强度：{self.profile.label}（目标长度 {self.profile.target_words}）。\n"
            f"本轮调度任务：{action}。\n"
            "必须推进讨论，避免复述；如果前两位模型在互相绕圈，请主动跳出，换证据、换视角或暂存分歧。\n"
            "输出建议结构：核心回应、理由/证据、对前文的修正或追问。不要输出 JSON。\n\n"
            f"用户原始话题：\n{self.state.topic}\n\n"
            f"讨论黑板摘要：\n{self.state.rolling_summary or '暂无摘要，当前处于讨论开局。'}\n\n"
            f"已提出的关键观点：\n{bullets(self.state.claims[-6:]) or '- 暂无'}\n\n"
            f"仍未解决的问题：\n{bullets(self.state.open_questions[-6:]) or '- 暂无'}\n\n"
            f"分歧或风险：\n{bullets(self.state.disagreements[-6:]) or '- 暂无'}\n\n"
            f"你之前的立场记录：\n{stance}\n\n"
            f"最近发言窗口：\n{recent_turns or '暂无，当前是第一轮发言。'}\n"
        )

    def update_after_turn(self, model, content: str, action: str):
        content = content or ""
        novelty = self._novelty(content)
        if novelty < 0.32 and len(self.state.turns) >= 2:
            self.state.stale_count += 1
        else:
            self.state.stale_count = max(0, self.state.stale_count - 1)
        if action == "跳出循环":
            self.state.escape_count += 1

        for key in list(self.state.pair_cooldowns.keys()):
            self.state.pair_cooldowns[key] -= 1
            if self.state.pair_cooldowns[key] <= 0:
                del self.state.pair_cooldowns[key]

        if self.state.turns:
            previous_id = self.state.turns[-1].model_id
            if previous_id and previous_id != model.id:
                self.state.pair_cooldowns[self._pair_key(previous_id, model.id)] = 2

        turn = DiscussionTurn(
            index=len(self.state.turns) + 1,
            model_id=model.id,
            model_name=model.display_name,
            content=content,
            action=action,
            novelty=novelty,
        )
        self.state.turns.append(turn)
        added_new = self._update_blackboard(model, content)
        # Content-level progress: did this turn add any new claim/question/
        # disagreement? Unlike token-set novelty this also catches two-model
        # debates that circle the same point with fresh wording.
        if added_new:
            self.state.no_progress_count = 0
        else:
            self.state.no_progress_count += 1
        return turn

    def should_run_judge(self):
        turn_count = len(self.state.turns)
        if turn_count < self.profile.min_turns_before_judge or turn_count >= self.round_limit:
            return False
        if turn_count % self.profile.judge_interval == 0:
            return True
        # Always give convergence/stop a chance right before the hard round cap,
        # even when the cap is not a multiple of judge_interval.
        return turn_count == self.round_limit - 1

    def build_judge_prompt(self):
        return (
            "你是多 Agent 科研讨论的结束裁判。请只输出 JSON，不要输出 Markdown。\n"
            "判断讨论是否已经充分覆盖用户问题，是否应该继续、收敛或停止。\n"
            "decision 只能是 continue、converge、stop。confidence 是 0 到 1。\n\n"
            f"用户话题：\n{self.state.topic}\n\n"
            f"讨论黑板：\n{json.dumps(self.state.public_dict(), ensure_ascii=False)}\n\n"
            "输出格式："
            '{"decision":"continue|converge|stop","confidence":0.0,"reason":"...","missing":["..."]}'
        )

    def record_judge_decision(self, content: str):
        decision = parse_judge_decision(content)
        self.state.judge_decisions.append(decision)
        return decision

    def should_stop(self, latest_judge=None):
        if len(self.state.turns) >= self.round_limit:
            return True, "达到轮次上限"
        if latest_judge and latest_judge.get("decision") == "stop" and float(latest_judge.get("confidence") or 0) >= 0.68:
            return True, latest_judge.get("reason") or "裁判模型认为讨论已充分"
        if self.state.stale_count >= 3 and len(self.state.turns) >= self.profile.min_turns_before_judge:
            return True, "连续多轮缺少新信息"
        if self.state.no_progress_count >= 3 and len(self.state.turns) >= self.profile.min_turns_before_judge:
            return True, "连续多轮没有新增观点/问题/分歧"
        return False, ""

    def _next_action(self, force_escape=False):
        index = len(self.state.turns) + 1
        if force_escape:
            return "跳出循环"
        if index == 1:
            return "提出问题框架"
        if index % 5 == 0:
            return "阶段小结"
        if index % 3 == 0:
            return "质疑补证"
        return "回应补充"

    def _recent_turns_text(self):
        lines = []
        for turn in self.state.turns[-self.profile.recent_turn_count:]:
            content = compact_text(turn.content, self.profile.recent_turn_chars)
            lines.append(f"- 第 {turn.index} 轮｜{turn.model_name}｜{turn.action}：{content}")
        return "\n".join(lines)

    def _recent_speaker_count(self, model_id):
        return sum(1 for turn in self.state.turns[-5:] if turn.model_id == model_id)

    def _would_bounce_pair(self, candidate_id):
        if len(self.state.turns) < 2:
            return False
        return self.state.turns[-2].model_id == candidate_id and self.state.turns[-1].model_id != candidate_id

    @staticmethod
    def _pair_key(left, right):
        if not left or not right:
            return ""
        return "->".join(sorted([left, right]))

    @staticmethod
    def _model_strength_score(model):
        score = 0.0
        name = f"{getattr(model, 'display_name', '')} {getattr(model, 'model_name', '')} {getattr(model, 'version_label', '')}".lower()
        if getattr(model, "support_thinking", False):
            score += 0.8
        score += min(float(getattr(model, "max_context", 0) or 0) / 1_000_000, 1.2)
        if any(word in name for word in ["pro", "max", "plus", "glm-5", "deepseek"]):
            score += 0.9
        if any(word in name for word in ["flash", "lite", "mini"]):
            score -= 0.4
        return score

    def _novelty(self, content):
        if not self.state.turns:
            return 1.0
        current = token_set(content)
        if not current:
            return 0.0
        scores = []
        for turn in self.state.turns[-3:]:
            previous = token_set(turn.content)
            if not previous:
                continue
            overlap = len(current & previous) / max(1, len(current | previous))
            scores.append(overlap)
        return 1.0 - max(scores or [0.0])

    def _update_blackboard(self, model, content):
        excerpt = compact_text(content, 320)
        self.state.agent_stances[model.id] = excerpt
        added = False
        if excerpt:
            added |= self._merge_unique("claims", extract_claims(content), 12)
        added |= self._merge_unique("open_questions", extract_questions(content), 12)
        added |= self._merge_unique("disagreements", extract_disagreements(content), 12)
        summary_piece = f"{model.display_name}：{excerpt}"
        joined = f"{self.state.rolling_summary}\n{summary_piece}".strip()
        self.state.rolling_summary = compact_text(joined, self.profile.summary_chars)
        return added

    def _merge_unique(self, attr, additions, limit):
        existing = getattr(self.state, attr)
        seen = set(existing)
        result = list(existing)
        added = False
        for item in additions:
            if not item or item in seen:
                continue
            result.append(item)
            seen.add(item)
            added = True
        setattr(self.state, attr, result[-limit:])
        return added


def normalize_speech_profile(value):
    key = str(value or "deep").strip().lower()
    return SPEECH_PROFILES.get(key, SPEECH_PROFILES["deep"])


def normalize_round_limit(value):
    try:
        number = int(value)
    except (TypeError, ValueError):
        return 12
    if number in ROUND_LIMITS:
        return number
    if number < 6:
        return 6
    if number > 40:
        return 40
    return min(ROUND_LIMITS, key=lambda item: abs(item - number))


def parse_judge_decision(content: str):
    raw = (content or "").strip()
    match = re.search(r"\{.*\}", raw, flags=re.S)
    if match:
        try:
            payload = json.loads(match.group(0))
            decision = str(payload.get("decision") or "continue").lower()
            if decision not in {"continue", "converge", "stop"}:
                decision = "continue"
            return {
                "decision": decision,
                "confidence": float(payload.get("confidence") or 0),
                "reason": str(payload.get("reason") or ""),
                "missing": payload.get("missing") if isinstance(payload.get("missing"), list) else [],
            }
        except (TypeError, ValueError, json.JSONDecodeError):
            pass
    lowered = raw.lower()
    if "stop" in lowered or "停止" in raw or "结束" in raw:
        return {"decision": "stop", "confidence": 0.7, "reason": compact_text(raw, 160), "missing": []}
    if "converge" in lowered or "收敛" in raw or "总结" in raw:
        return {"decision": "converge", "confidence": 0.62, "reason": compact_text(raw, 160), "missing": []}
    return {"decision": "continue", "confidence": 0.5, "reason": compact_text(raw, 160), "missing": []}


def choose_judge_model(models, default_model_id=None):
    candidates = [model for model in models if model]
    if not candidates:
        return None
    for model in candidates:
        if model.id == default_model_id:
            return model
    return sorted(candidates, key=OpenDiscussionController._model_strength_score, reverse=True)[0]


def compact_text(text, limit):
    normalized = " ".join((text or "").split())
    if len(normalized) <= limit:
        return normalized
    return normalized[: max(0, limit - 3)].rstrip() + "..."


def token_set(text):
    normalized = (text or "").lower()
    words = re.findall(r"[\w\u4e00-\u9fff]{2,}", normalized)
    return set(words)


def split_sentences(text):
    parts = re.split(r"(?<=[。！？!?；;])\s*", text or "")
    return [part.strip() for part in parts if part.strip()]


def extract_claims(content):
    claims = []
    for sentence in split_sentences(content)[:4]:
        if len(sentence) < 12:
            continue
        claims.append(compact_text(sentence, 180))
    return claims


def extract_questions(content):
    questions = []
    for sentence in split_sentences(content):
        if "?" in sentence or "？" in sentence or any(word in sentence for word in ["需要确认", "待验证", "缺少", "问题是"]):
            questions.append(compact_text(sentence, 180))
    return questions


def extract_disagreements(content):
    markers = ["但是", "然而", "不过", "反例", "风险", "不足", "质疑", "分歧", "漏洞", "缺陷"]
    disagreements = []
    for sentence in split_sentences(content):
        if any(marker in sentence for marker in markers):
            disagreements.append(compact_text(sentence, 180))
    return disagreements


def append_unique(existing, additions, limit):
    seen = set(existing)
    result = list(existing)
    for item in additions:
        if not item or item in seen:
            continue
        result.append(item)
        seen.add(item)
    return result[-limit:]


def bullets(items):
    return "\n".join(f"- {item}" for item in items if item)
