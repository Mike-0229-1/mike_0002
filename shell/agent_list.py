"""The agent 名單: the Remote Agents that this project can use, in agents.json (docs/adr/0008, docs/design/page-question.md).

This module reads, checks and writes the file, and it knows nothing about HTTP or .env.
Read the file again for each use: a git pull can change it while VCStage runs.
The file is in git. It never holds an Email, a password, a token or the address of the platform.
"""

from __future__ import annotations

import itertools
import json
import os
import threading
import time
from pathlib import Path
from typing import Callable

FIELDS = ("name", "purpose", "app_id", "app_name")   # of one agent; VCStage keeps all other fields
SAVE_LOCK = threading.Lock()   # one save at a time
FILE_LOCK = threading.Lock()   # only for the moment of one read or one replace: on Windows they refuse each other
RETRY_SECONDS = (0.02, 0.05, 0.1, 0.2)   # the waits while another program, such as git or an editor, has the file


class BadList(Exception):
    """This agent 名單 cannot be used. The text is the Chinese reason."""


class BrokenFile(BadList):
    """agents.json is there, but it cannot be used."""


def with_file(action: Callable):
    """Read or replace a file, such as agents.json. It tries again for a short time when another program has the file."""
    for seconds in (*RETRY_SECONDS, None):
        try:
            with FILE_LOCK:
                return action()
        except PermissionError:
            if seconds is None:
                raise
        time.sleep(seconds)


def load(path: Path) -> dict | None:
    """The agent 名單, or None when the project has no agents.json. The names have no spaces around them."""
    try:
        text = with_file(path.read_bytes).decode("utf-8-sig")   # some Windows editors add a BOM
    except FileNotFoundError:
        return None
    except OSError as error:
        raise BrokenFile(f"讀不到檔案（{error.strerror}）")
    except UnicodeDecodeError:
        raise BrokenFile("檔案不是 UTF-8 文字")
    for number, line in enumerate(text.split("\n"), start=1):
        if line.startswith("<<<<<<< "):
            raise BrokenFile(f"第 {number} 行有 git 合併衝突的記號")
    try:
        return check(json.loads(text))
    except json.JSONDecodeError as error:
        raise BrokenFile(f"第 {error.lineno} 行的 JSON 寫錯了")
    except (ValueError, RecursionError):   # a number or a nesting that Python does not accept
        raise BrokenFile("JSON 寫錯了")
    except BadList as error:
        raise BrokenFile(str(error))


def save(path: Path, space_id: int, default: str, agents: list[dict], rebuild: bool = False) -> Path | None:
    """Check the new agent 名單 and write it. The fields that VCStage does not know stay.

    Each agent can have old_name, its name in the file now. So a new name does not lose the other fields.
    A broken file raises BrokenFile and stays as it is. Only with rebuild, when the student chose 重新建立名單,
    the new list takes its place. Then the broken file stays as a .bak file, and save returns the path of that file.
    """
    with SAVE_LOCK:
        try:
            old, broken = load(path) or {}, False
        except BrokenFile:
            if not rebuild:
                raise
            old, broken = {}, True
        if rebuild and old:   # for example, a git pull repaired the file after the student pressed the button
            raise BadList("agents.json 現在可以用了，不用重新建立。請按「取消」，看現在的名單")
        before = {agent["name"]: agent for agent in old.get("agents", [])}
        merged = []
        for agent in agents:
            agent = dict(agent)
            old_name = agent.pop("old_name", None)
            merged.append({**before.get(old_name, {}), **agent})
        if len(merged) == 1:
            default = merged[0].get("name")   # the only agent is the default
        new = check({**old, "space_id": space_id, "default": default, "agents": merged})
        # Write a second file first: a crash in the middle must not leave half a list.
        part, backup = path.with_name(path.name + ".tmp"), None
        try:
            part.write_text(json.dumps(new, ensure_ascii=False, indent=2) + "\n", encoding="utf-8", newline="\n")
            if broken:
                backup = keep_broken(path)
            with_file(lambda: os.replace(part, path))
        except OSError:
            if backup is not None:   # the broken file is still in its place
                backup.unlink(missing_ok=True)
            raise
        finally:
            part.unlink(missing_ok=True)
        return backup


def keep_broken(path: Path) -> Path:
    """Copy the broken file to the first free name: agents.json.bak, agents.json.bak.2, and so on.

    A copy, not a rename: agents.json must not be missing for a moment, because then the App in .env counts.
    """
    content = with_file(path.read_bytes)
    for number in itertools.count(1):
        backup = path.with_name(path.name + (".bak" if number == 1 else f".bak.{number}"))
        try:
            with backup.open("xb") as file:   # x: never write over an older one
                file.write(content)
            return backup
        except FileExistsError:
            pass


def default_agent(agents: dict) -> dict:
    """The 預設 agent of a loaded agent 名單."""
    return next(agent for agent in agents["agents"] if agent["name"] == agents["default"])


def find(agents: dict, name: str) -> dict | None:
    """The agent with this name in a loaded agent 名單, or None. Spaces around the name do not count."""
    return next((agent for agent in agents["agents"] if agent["name"] == name.strip()), None)


def check(data) -> dict:
    """The agent 名單 with no spaces around the names. BadList when one part is missing or wrong."""
    if not isinstance(data, dict):
        raise BadList("最外層要是 { }")
    if not is_number(data.get("space_id")):
        raise BadList("space_id 要是整數")
    if not isinstance(data.get("default"), str):
        raise BadList("default 要是文字")
    if not isinstance(data.get("agents"), list):
        raise BadList("agents 要是 [ ]")
    agents = [check_agent(agent, number) for number, agent in enumerate(data["agents"], start=1)]
    if not agents:
        raise BadList("名單裡沒有 agent")
    names = [agent["name"] for agent in agents]
    for name in names:
        if names.count(name) > 1:
            raise BadList(f"名字「{name}」重複了")
    default = data["default"].strip()
    if not default:
        raise BadList("還沒有選預設 agent")
    if default not in names:
        raise BadList(f"預設 agent「{default}」不在名單裡")
    return {**data, "default": default, "agents": agents}


def check_agent(agent, number: int) -> dict:
    if not isinstance(agent, dict):
        raise BadList(f"第 {number} 個 agent 要是 {{ }}")
    for field in FIELDS:
        if field not in agent:
            raise BadList(f"第 {number} 個 agent 少了 {field}")
    for field in ("name", "purpose", "app_name"):
        if not isinstance(agent[field], str):
            raise BadList(f"第 {number} 個 agent 的 {field} 要是文字")
    if agent["app_id"] is not None and not is_number(agent["app_id"]):   # null: no App chosen yet
        raise BadList(f"第 {number} 個 agent 的 app_id 要是整數或 null")
    name = agent["name"].strip()
    if not name:
        raise BadList(f"第 {number} 個 agent 沒有名字")
    return {**agent, "name": name}


def is_number(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)   # in Python, true is also an int
