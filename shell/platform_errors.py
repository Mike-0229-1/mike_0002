"""What the platform said when something went wrong, without secrets (docs/design/make-agent.md, section 8.1).

details() makes the 詳細內容 that the student can open. mitac.py is the only caller, so no other code sees the raw
text of the platform. Only the right side of VCStage may show the 詳細內容: not the stage, not another computer.
"""

from __future__ import annotations

import json
import re

HIDDEN = "（已隱藏）"
NOT_JSON = "不是 JSON"
LONGEST = 500       # characters of the platform text on the screen
READ_AT_MOST = 20000
SHORTEST_SECRET = 6   # a shorter one is also a part of normal words

# The step in which the platform failed. The student sees this text.
CHECK_SPACE, MAKE_AGENT, MAKE_APP, ATTACH = "檢查 Space", "建立 agent", "準備聊天", "接上聊天"
READ_TOOLS, ADD_TOOLS, READ_BACK = "讀工具清單", "接上工具", "讀回來核對"
UPDATE_AGENT, CHAT = "更新 agent", "聊天"
CHECK_USE, DELETE_AGENT = "檢查誰在用它", "刪除 agent"

_URL = re.compile(r"(https?://)(?:[^\s/@\"'<>]*@)?([^\s?#\"'<>]*)(?:[?#][^\s\"'<>]*)?", re.I)
_QUOTED = r"""\\+"[^"]*"|\\*"(?:\\.|[^"\\])*"?|\\*'(?:\\.|[^'\\])*'?"""
_NAME = r"[\w-]{0,40}(?:key|token|secret|passwd|authorization|credential|金鑰|權杖)"
_PASSWORD = r"[\w-]{0,40}(?:password|密碼)"
_IS = r"""\\*["']?(?:\s+\w{1,20}){0,2}\s*(?:[:=：]|\bis\b|為|是)\s*"""
_SECRETS = [
    re.compile(r"\b(?:Bearer|Basic)\s+[^\s\"',;]+", re.I),
    re.compile(r"\beyJ[\w-]{5,}(?:\.[\w-]*){0,4}"),                       # a JWT
    re.compile(r"\b(?:sk-|AIza|gh[pousr]_|xox[a-z]-)[\w-]{6,}"),          # keys of the usual services
    re.compile(r"[^\s\"'<>@:,;=()]{1,64}(?:@|%40)[\w-]+(?:\.[\w-]+)+"),   # an Email
]
_NAMED = [
    re.compile(rf"({_PASSWORD}{_IS})(?:{_QUOTED}|[^\n]+)", re.I),         # a password can have spaces
    re.compile(rf"({_NAME}{_IS})(?:{_QUOTED}|[^\s,;&}}\]]+)", re.I),
    re.compile(rf"((?:{_NAME}|{_PASSWORD})\s+)(?:{_QUOTED}|(?=\S*\d)\S{{6,}})", re.I),   # token abc123
]


def details(step: str, status: int | None, body: bytes | None = None, error_type: str | None = None,
            secrets: tuple[str | None, ...] = ()) -> dict:
    """{"step", "status", "error_type", "platform_says"}. status is None when no answer came.

    body: the answer of the platform. secrets: the Email and the token of the login."""
    answer = read_answer(body) if body else None
    error_type = error_type or error_type_of(answer)
    says = NOT_JSON if body and body.strip() and answer is None else platform_says(answer)
    return {"step": step, "status": status, "error_type": error_type and hide(error_type, secrets),
            "platform_says": hide(says, secrets)}


def read_answer(body: bytes):
    """The JSON of an answer, or None. When a chat fails at once, the JSON is in an SSE line (Ch.14)."""
    text = body.decode("utf-8", "replace").strip()
    line = next((line for line in text.splitlines() if line.startswith("data:")), None)
    for candidate in (text, line and line[len("data:"):]):
        try:
            return json.loads(candidate) if candidate else None
        except (ValueError, RecursionError):
            pass
    return None


def error_type_of(answer) -> str | None:
    found = answer.get("error_type") if isinstance(answer, dict) else None
    return str(found) if found else None


def platform_says(answer) -> str:
    """Only detail, error and agent_id. The rest can hold what VCStage sent."""
    if not isinstance(answer, dict):
        return ""
    parts = [field_text(answer[field]) for field in ("detail", "error") if answer.get(field)]
    if answer.get("agent_id") is not None:
        parts.append(f"agent_id: {answer['agent_id']}")
    return "\n".join(parts)


def field_text(value) -> str:
    if isinstance(value, list):   # 422: one item for each wrong field. input is what VCStage sent
        return "\n".join(filter(None, map(item_text, value)))
    return value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)


def item_text(item) -> str:
    if not isinstance(item, dict):
        return str(item)
    place = item.get("loc")
    place = ".".join(map(str, place)) if isinstance(place, list) else str(place or "")
    kind = f"（{item['type']}）" if item.get("type") else ""
    return f"{place}：{item.get('msg') or ''}{kind}"


def hide(text: str, secrets: tuple[str | None, ...] = ()) -> str:
    """The text without Emails, passwords, tokens and keys, at most LONGEST characters."""
    if len(text) > READ_AT_MOST:   # and not the last word: it can be half a secret, which no rule finds
        text = re.sub(r"\S+\Z", "", text[:READ_AT_MOST])
    for secret in secrets:
        if secret and len(secret) >= SHORTEST_SECRET:
            text = re.sub(re.escape(secret), HIDDEN, text, flags=re.I)
    text = _URL.sub(r"\1\2", text)
    for pattern in _SECRETS:
        text = pattern.sub(HIDDEN, text)
    for pattern in _NAMED:
        text = pattern.sub(rf"\1{HIDDEN}", text)
    return text if len(text) <= LONGEST else text[:LONGEST - 1] + "…"
