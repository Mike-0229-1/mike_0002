"""Space 裡其他的: the agents of the Space that this project does not use (docs/design/make-agent.md, 11.2.2).

The student can only use them. This module only reads the platform, and it knows nothing about HTTP entries or .env.

Memory keeps the answers of one login and one Space. KeptReads looks like the client and asks each question one
time, so the two lists of step 2 share their answers. read_space() reads the Space, others() makes the rows, and
find_person() asks the platform again before the chat goes to one of them.
"""

from __future__ import annotations

import threading
import time
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass, field
from datetime import datetime

from .agent_files import CONTROL
from .mitac import AuthError, ForbiddenError, MitacError, NotFoundError
from .my_tools_elsewhere import is_made_by_vcstage
from .project_agents_list import parent_of

KEEP_SECONDS = 60
AT_ONCE = 8         # calls to the platform at the same time
MOST_GROUPS = 20    # agents that are not llm. With more of them, nobody asks for their 子代理
NAME_CHARS, PURPOSE_CHARS = 40, 200

CANNOT_READ = "現在讀不到。"
ONLY_CHAT = "你的帳號只看得到可以聊天的 agent。"
NOT_ALL = "還有沒讀到的。"
SAVE_FIRST = "要和它們聊，請先在上面選好現在的 agent，按一次「儲存」。"
NOT_READY = "還沒準備好，現在不能聊天。"
PART = "是別的 agent 的一部分"
TEMPLATE = "範本"


# --- the answers of the platform


class KeptReads:
    """The client of one login, but each question goes to the platform one time, and at most AT_ONCE at a time."""

    KEPT = {"list_apps", "list_all_agents", "get_agent", "parent_agent", "list_sessions"}

    def __init__(self, client):
        self._client, self.since = client, time.monotonic()
        self._answers: dict[tuple, Future] = {}
        self._lock, self._slots = threading.Lock(), threading.BoundedSemaphore(AT_ONCE)

    def __getattr__(self, name: str):
        ask = getattr(self._client, name)
        if name not in self.KEPT:
            return ask

        def once(*args, **more):
            key = (name, args, tuple(sorted((key, value) for key, value in more.items() if key != "step")))
            with self._lock:
                answer, is_new = self._answers.get(key), key not in self._answers
                if is_new:
                    answer = self._answers[key] = Future()
            if is_new:
                try:
                    with self._slots:
                        answer.set_result(ask(*args, **more))
                except BaseException as error:
                    answer.set_exception(error)
            return answer.result()
        return once

    def forget_failures(self) -> None:
        """The next check asks again when the platform gave no clear answer. A 403 and a 404 are clear."""
        with self._lock:
            for key, answer in list(self._answers.items()):
                error = answer.exception() if answer.done() else None
                if error and not isinstance(error, (ForbiddenError, NotFoundError)):
                    del self._answers[key]


@dataclass
class Space:
    """What the platform said about one Space."""

    agents: list[dict]                       # the basic fields. When limited: the Apps
    chat: dict[int, int | None]              # the agents that can chat, and their App. None: nobody knows which App
    parts: set[int] = field(default_factory=set)   # the agents that are a part of another one
    limited: bool = False                    # this account cannot list the agents, only the Apps
    more: bool = False                       # the platform has more agents than it gave
    at: str = field(default_factory=lambda: datetime.now().strftime("%H:%M"))


class Memory:
    """The answers for one login and one Space. Another login or another Space drops them."""

    def __init__(self):
        self._lock = threading.Lock()
        self.forget()

    def forget(self) -> None:
        with self._lock:
            self._owner, self._work, self._reads, self._good = None, None, None, None

    def reads(self, client, space: int, work: object, opened: bool = False, again: bool = False) -> KeptReads:
        """The answers to use now. again: 重新讀取. opened: the student opened the screen, so old answers do not count.
        work: the last result of VCStage's own work. A new one can have changed the platform."""
        with self._lock:
            if self._owner is None or self._owner[0] is not client or self._owner[1] != space:
                self._owner, self._reads, self._good = (client, space), None, None
            is_old = self._reads is not None and opened and time.monotonic() - self._reads.since > KEEP_SECONDS
            if self._reads is None or again or is_old or work is not self._work:
                self._reads, self._work = KeptReads(client), work
            reads = self._reads
        reads.forget_failures()
        return reads

    def remember(self, reads: KeptReads, found: Space) -> None:
        with self._lock:
            if reads is self._reads:
                self._good = found

    def last_good(self, reads: KeptReads) -> Space | None:
        with self._lock:
            return self._good if reads is self._reads else None


def read_space(client, space: int) -> Space:
    """All agents of the Space, and which of them can chat. AuthError and other errors go out."""
    try:
        agents, more = client.list_all_agents(space)
    except ForbiddenError:
        return only_apps(client.list_apps(space))
    apps = client.list_apps(space)
    if apps and not any("parent_agent_id" in app for app in apps):   # maybe the list never says it
        chat = {agent["id"]: None for agent in client.list_all_agents(space, can_chat=True)[0]}
    else:   # of several Apps, the one with the lowest number
        chat = {app["parent_agent_id"]: app["id"] for app in sorted(apps, key=lambda app: app["id"], reverse=True)
                if app.get("parent_agent_id") is not None}
    return Space(agents, chat, parts_of(client, space, agents), more=more)


def only_apps(apps: list[dict]) -> Space:
    """This account cannot list the agents, so each App that can chat takes the place of its agent."""
    if any("parent_agent_id" in app for app in apps):
        apps = [app for app in apps if app.get("parent_agent_id") is not None]
    return Space(apps, {}, limited=True)


def parts_of(client, space: int, agents: list[dict]) -> set[int]:
    groups = [agent["id"] for agent in agents if agent.get("type") not in (None, "llm")]
    if not groups or len(groups) > MOST_GROUPS:
        return set()

    def parts(number: int) -> set[int]:
        try:
            whole = client.get_agent(space, number)
        except AuthError:
            raise
        except MitacError:   # then its parts have no mark
            return set()
        tools = whole.get("tools")
        return numbers_in(whole.get("sub_agent")) | numbers_in(tools.get("agents") if isinstance(tools, dict) else None)

    with ThreadPoolExecutor(max_workers=AT_ONCE) as pool:
        return set().union(*pool.map(parts, groups))


def numbers_in(value) -> set[int]:
    """The numbers of the agents in this field: one or a list, each one a number or an object."""
    if isinstance(value, dict):
        value = value.get("agent_id", value.get("id", value.get("agents")))
    if isinstance(value, list):
        return set().union(*map(numbers_in, value))
    return {value} if type(value) is int else set()


# --- the rows


def shown(memory: Memory, reads: KeptReads, space: int, used: list[dict], work: list[dict], has_list: bool) -> dict:
    """The block 「Space 裡其他的」: {"agents", "notes", "failed", "details"}. AuthError goes out.

    used: the rows of 「這個專案在用」. work: the half-done work of this project. has_list: the project has an agent 名單,
    so the chat can go to one of these agents."""
    details, failed, notes = None, False, []
    try:
        found = read_space(reads, space)
        memory.remember(reads, found)
    except AuthError:
        raise
    except MitacError as error:
        is_closed = isinstance(error, (ForbiddenError, NotFoundError))   # the whole Space
        found = None if is_closed else memory.last_good(reads)
        details, failed, notes = error.details, True, [CANNOT_READ + (f"這是 {found.at} 讀到的。" if found else "")]
    rows = others(found, used, work, has_list) if found else []
    if found:
        notes += [text for text, fits in ((ONLY_CHAT, found.limited), (NOT_ALL, found.more),
                                          (SAVE_FIRST, rows and not has_list)) if fits]
    return {"agents": rows, "notes": notes, "failed": failed, "details": details}


def others(found: Space, used: list[dict], work: list[dict], has_list: bool) -> list[dict]:
    """The rows. First who can chat, then who cannot yet, then the parts of other agents, then the 範本."""
    used = [row for row in used if row["state"] != "other_agent" or row["file"] is None]   # that one is not ours
    agent_ids = {item.get("agent_id") for item in [*used, *work]} - {None}
    app_ids = {item.get("app_id") for item in [*used, *work]} - {None}
    names = {item.get("platform_name") for item in work} - {None}
    rows = []
    for agent in found.agents:
        if found.limited:
            agent_id, app_id, can_chat = agent.get("parent_agent_id"), agent["id"], True
        else:
            agent_id, app_id, can_chat = agent["id"], found.chat.get(agent["id"]), agent["id"] in found.chat
        if agent_id in agent_ids or app_id in app_ids or agent["name"] in names:
            continue
        name, purpose = names_of(agent)
        is_part, is_template = agent_id in found.parts, agent.get("template") is True
        notes = [text for text, fits in ((PART, is_part), (TEMPLATE, is_template), (NOT_READY, not can_chat)) if fits]
        row = {"agent_id": agent_id, "app_id": app_id, "name": name, "purpose": purpose, "notes": notes,
               "can_chat": can_chat and has_list, "use_text": use_text(name, agent_id) if can_chat else None}
        rows.append((3 if is_template else 2 if is_part else 0 if can_chat else 1, row))
    return [row for _group, row in sorted(rows, key=lambda pair: pair[0])]


def use_text(name: str, agent_id: int | None) -> str:
    """讓網頁用它: what the student gives to the Coding Agent."""
    number = "" if agent_id is None else f"（編號 {agent_id}）"
    return f"請讓我的網頁用 Space 裡的「{name}」{number}。先問我要放在哪一頁。"


def names_of(agent: dict) -> tuple[str, str]:
    """The name and the 用途 that the student sees. Other people wrote them, so they are one short line."""
    name, purpose = str(agent["name"]), str(agent.get("description") or "")
    if is_made_by_vcstage(agent):
        name, _colon, purpose = purpose.partition("：")
    return one_line(name, NAME_CHARS), one_line(purpose, PURPOSE_CHARS)


def one_line(text: str, most: int) -> str:
    text = " ".join(CONTROL.sub(" ", text).split())
    return text if len(text) <= most else text[:most - 1] + "…"


# --- 和它聊


def find_person(client, space: int, agent_id: int | None, app_id: int | None) -> dict | None:
    """{name, agent_id, app_id} of an agent of the Space, or None when it cannot chat now. It asks the platform again.

    agent_id None: this account cannot list the agents, so only the App is known. Errors go out."""
    if agent_id is None:
        app = next((app for app in client.list_apps(space) if app["id"] == app_id), None)
        agent_id = app and app.get("parent_agent_id")
    else:
        apps = sorted(client.list_apps(space, agent_id=agent_id), key=lambda app: app["id"])
        app = next((app for app in apps if parent_of(client, space, app, agent_id) == agent_id), None)
    if app is None:
        return None
    source = app
    if agent_id is not None:
        try:
            source = client.get_agent(space, agent_id)
        except ForbiddenError:   # it can chat, but this account cannot read it
            pass
        except NotFoundError:
            return None
    return {"name": names_of(source)[0], "agent_id": agent_id, "app_id": app["id"]}
