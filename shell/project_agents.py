"""建立 an agent for this project on the platform (docs/design/make-agent.md, section 6).

The rules are here. agent_files.py reads and writes the files, mitac.py talks to the platform, and the window shows
the answers. This module knows nothing about HTTP entries or .env.

make() writes the Agent 設定 and half-done work (.vcstage/made-agents.json) before it asks the platform for anything.
The work has the name of the agent on the platform. So after an interruption, resume() finds what is already there
and does not make a second one. Nothing here changes or deletes an agent that this work did not make.
"""

from __future__ import annotations

import secrets
import string
import threading
import time
from dataclasses import asdict
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

from . import agent_files, agent_list
from .agent_files import ALL_TOOLS, MY_TOOLS, Place, Settings, same_text
from .mitac import (AuthError, BadAnswerError, ForbiddenError, MitacClient, MitacError, NetworkError, NotFoundError,
                    TooManyError)
from .platform_errors import ADD_TOOLS, ATTACH, MAKE_AGENT, MAKE_APP

VANS_MCP_HOST = "mcp.vanscoding.com"   # the teacher chooses the name of the MCP server, so only its address counts
MY_TOOL_NAMES = ["list_my_tools", "use_my_tool"]
LOOK_AGAIN_SECONDS = 5.0   # after a call with no answer, the platform can need a moment to finish it
NAME_TRIES = 4             # the first name on the platform, and at most 3 other ones
NO_ANSWER = (NetworkError, BadAnswerError)   # nobody knows if the platform did it

MESSAGES = {
    "not_logged_in": "還沒登入。請先打開右邊的「Agent 設定」登入。",
    "login_ended": "登入過期了。請再登入，再按一次。做好的部分會留著。",
    "busy": "正在處理另一個 agent。請等一下。",
    "fields_wrong": "有欄位要改。請看欄位下面的說明。",
    "old_project": "請先在第 2 步選好現在的 agent，按一次「儲存」，再建立新的。",
    "space_no_access": "你的帳號不能用這個 Space。請在第 2 步選自己的 Space。",
    "space_gone": "找不到這個 Space。請在第 2 步選自己的 Space。",
    "no_right": "你的帳號現在不能建立或更新 agent，請告訴老師。",
    "no_model": "這個 Space 還沒有設定模型，請告訴老師。",
    "model_unknown": "現在看不到這個 Space 有沒有設定模型，所以沒有建立。請等一下再按一次。",
    "agent_unhealthy": "平台說它還不能聊天。請到 Agent Builder 看一下，或問老師。",
    "network": "連不到 Agent Builder。請檢查網路，再按一次。",
    "not_sure": "連線斷了，不知道平台有沒有做完。請等一下再按一次，VCStage 會先檢查。",
    "not_applied": "平台說收到了，但是內容沒有變。請等一下再按一次。",
    "tools_stuck": "接上工具以後它不能聊天，而且 VCStage 拿不掉工具。請到 Agent Builder 拿掉它的 vans-mcp。",
}
# The student can press again with no other step first.
RETRY = {"busy", "model_unknown", "agent_unhealthy", "too_many", "network", "not_sure", "platform_error",
         "not_written", "not_applied", "tools_stuck"}

# Why the new agent has no tools (section 6.4). It can chat.
NO_VANS_MCP = "這個 Space 沒有 vans-mcp，所以它只能聊天。請問老師。"
NOT_AUTHORIZED = "它可以聊天，但是還沒接上工具，因為 vans-mcp 還沒有授權。先做第 3 步授權，再建立的 agent 才會有工具。"
NOT_OPEN = "你的帳號還沒有開放「我的工具」，所以它只能聊天。請問老師。"
TOOLS_UNREACHABLE = "它可以聊天，但是現在接不上工具。"
TOOLS_NOT_STORED = "它可以聊天，但是平台沒有存下工具。"
TOOLS_TAKEN_OUT = "它可以聊天，但是沒有工具：接上工具以後平台說它不能聊天，所以 VCStage 拿掉了工具。"
TOOLS_UNCLEAR = "它在平台上接了 vans-mcp，但是沒有寫是哪些工具，所以 VCStage 沒有改。請到 Agent Builder 看一下。"
HEALTH_UNKNOWN = "工具接上了，但是平台沒有回答它能不能聊天。請和它說一句話試試看。"
MODEL_WRITTEN = "平台要寫明模型，所以寫了現在的預設。老師以後換模型時，它不會跟著換。"
FILE_CHANGED = "Agent 設定在中斷以後改過。平台上是改以前的內容，因為更新還沒做好。"


class Stop(Exception):
    """The work stops here. The student sees the message, and can open the details."""

    def __init__(self, code: str, message: str | None = None, details: dict | None = None,
                 fields: dict[str, str] | None = None):
        super().__init__(message or MESSAGES[code])
        self.code, self.details, self.fields = code, details, fields

    def result(self, file: str | None) -> dict:
        return {"ok": False, "code": self.code, "message": str(self), "details": self.details,
                "retry": self.code in RETRY, "file": file, **({"fields": self.fields} if self.fields else {})}


def not_ready_yet(what: str) -> Stop:
    return Stop("not_ready_yet", f"這個還沒做好：{what}。什麼都沒有改。")


def cannot_match(name: str) -> Stop:
    return Stop("cannot_match", f"平台上有一個 {name}，但是和剛才送出的不一樣，所以停下來，什麼都沒有改。"
                                "請到 Agent Builder 看一下，或問老師。")


def name_taken(name: str) -> Stop:
    return Stop("name_taken", f"這個專案已經有另一個「{name}」。請換一個名字。")


def not_written(error: OSError) -> Stop:
    file = Path(str(error.filename)).name.removesuffix(".tmp") if error.filename else "檔案"
    return Stop("not_written", f"寫不了 {file}。請關掉正在使用它的程式，再按一次。")


def explain(client: MitacClient, space_id: int | None, error: MitacError) -> Stop:
    """The Stop for an error of the platform. space_id is None when the call was not about one Space."""
    code, message = "platform_error", f"平台出錯了（{error.status}）。請等一下再按一次。"
    if isinstance(error, AuthError):
        code, message = "login_ended", None
    elif isinstance(error, NetworkError):
        code, message = "network", None
    elif isinstance(error, TooManyError):
        code, message = "too_many", str(error)
    elif isinstance(error, ForbiddenError):
        code, message = "no_right", None
        try:   # the whole Space, or only the right to make an agent?
            if space_id is not None:
                client.list_apps(space_id)
        except ForbiddenError:
            code = "space_no_access"
        except MitacError:
            pass
    elif isinstance(error, BadAnswerError):
        message = str(error)
    elif error.status in (400, 409, 422):
        says = ((error.details or {}).get("platform_says") or "平台沒有說原因").replace("\n", "；").rstrip("。.")
        code, message = "refused", f"平台不接受這份內容：{says}。"
    return Stop(code, message, error.details)


class ProjectAgents:
    """建立, 繼續 and the state of the work. One work at a time. Each function can take minutes, so call it in a thread.

    client: gives the login of the student, or None.
    old_project: does .env have a Space and an App? It counts only when the project has no agent 名單.
    login_ended: gets the client whose login the platform does not accept any more."""

    def __init__(self, root: Path, client: Callable[[], MitacClient | None], old_project: Callable[[], bool],
                 login_ended: Callable[[MitacClient], None], sleep: Callable[[float], None] = time.sleep):
        self._root, self._client, self._old_project = root, client, old_project
        self._login_ended, self._sleep = login_ended, sleep
        self._lock = threading.Lock()   # held for the whole work
        self._running: dict | None = None
        self._last: dict | None = None

    def work(self) -> dict:
        """The work that runs now, and the last result. The window reads it again after F5."""
        return {"running": self._running, "last": self._last}

    def plan(self, do: str, file: str | None = None) -> dict:
        """What the window shows before the student presses the button. It changes nothing."""
        try:
            if do == "create":
                return self._answer(self._plan_create)
            if do == "send":
                return self._answer(lambda client: self._plan_send(client, file))
            raise not_ready_yet("這個動作")
        except Stop as stop:
            return stop.result(None)

    def make(self, fields: dict, space_id: int | None = None) -> dict:
        """建立. space_id: the Space that the student chose, when the project has no agent 名單 yet."""
        name = fields.get("name")
        return self._work("create", None, name.strip() if isinstance(name, str) else "",
                          lambda client: self._make(client, fields, space_id))

    def resume(self, file: str) -> dict:
        """繼續 the half-done work for agents/<file>.md."""
        return self._work("send", file, "", lambda client: self._resume(client, file))

    # --- around each call

    def _answer(self, action: Callable[[MitacClient], dict]) -> dict:
        """Run the action with the login of now. Each expected failure is a Stop."""
        client = self._client()   # the work keeps this one: another login in the middle does not change it
        if client is None or not client.token:
            raise Stop("not_logged_in")
        try:
            return action(client)
        except Stop as stop:
            if stop.code == "login_ended":
                self._login_ended(client)
            raise
        except agent_files.BrokenRecord as error:
            raise Stop("record_broken", str(error))
        except agent_list.BadList as error:
            raise Stop("list_broken", f"agent 名單（agents.json）壞了：{error}。請打開「Agent 設定」。")
        except OSError as error:
            raise not_written(error)

    def _work(self, do: str, file: str | None, name: str, action: Callable[[MitacClient], dict]) -> dict:
        if not self._lock.acquire(blocking=False):
            return Stop("busy").result(file)
        try:
            self._running = {"do": do, "file": file, "name": name}
            try:
                result = self._answer(action)
            except Stop as stop:
                can_go_on = stop.code not in ("not_ready_yet", "no_such_file")
                result = stop.result(self._running["file"] if can_go_on else None)
            self._last = {**result, "do": do}
            return result
        finally:
            self._running = None
            self._lock.release()

    # --- plan

    def _plan_create(self, client: MitacClient) -> dict:
        agents = self._agents()
        if agents is not None:
            default_model(client, agents["space_id"])
            return {"ok": True, "do": "create", "space_id": agents["space_id"], "spaces": []}
        try:
            spaces = [{"id": space["id"], "name": space.get("name") or f"#{space['id']}"}
                      for space in client.list_spaces()]
        except MitacError as error:
            raise explain(client, None, error)
        except (ValueError, KeyError, TypeError, AttributeError):
            raise Stop("platform_error", "平台回傳的 Space 清單格式不對。請等一下再試一次。")
        return {"ok": True, "do": "create", "space_id": None, "spaces": spaces}

    def _plan_send(self, client: MitacClient, file: str | None) -> dict:
        work = self._half_done(self._place(client), self._agents(), file)
        message = "agent 已經在 Agent Builder 建好了。接下來會讓它可以聊天，再放進 agent 名單。" if work.get("agent_id") \
            else "會在 Agent Builder 建立它，再放進 agent 名單。"
        return {"ok": True, "do": "send", "file": file, "name": work["sent"]["name"], "message": message}

    # --- 建立 and 繼續

    def _make(self, client: MitacClient, fields: dict, space_id: int | None) -> dict:
        settings = settings_from(fields)
        agents = self._agents()
        if agents is not None:
            if space_id not in (None, agents["space_id"]):
                raise not_ready_yet("換 Space")
            space_id = agents["space_id"]
        elif space_id is None:
            raise Stop("fields_wrong", fields={"space_id": "請選一個 Space。"})
        self._check_name(agents, settings.name)
        if agents is None:   # before the file: with a wrong Space the student can still choose another one
            default_model(client, space_id)
        file = agent_files.create(self._root, settings)
        work = {"kind": "make", "file": file, "space_id": space_id, "platform_name": platform_name(file),
                "sent": asdict(settings), "mcp_id": None, "tool_names": [], "agent_id": None, "app_id": None}
        try:
            agent_files.put_work(self._place(client), work)
        except OSError:
            agent_files.settings_path(self._root, file).unlink(missing_ok=True)   # nobody could go on with it
            raise
        self._running = {**self._running, "file": file}
        return self._send(client, work)

    def _resume(self, client: MitacClient, file: str) -> dict:
        agents, place = self._agents(), self._place(client)
        done = self._done(place, agents, file)
        if done:
            return done
        work = self._half_done(place, agents, file)
        now = agent_files.read_one(agent_files.settings_path(self._root, file)).settings
        if not work.get("agent_asked"):   # the platform has nothing yet, so the file of now counts
            if now:
                work["sent"] = asdict(now)
            if work["sent"]["tools"] == ALL_TOOLS:
                raise not_ready_yet(f"「{ALL_TOOLS}」")
            self._check_name(agents, work["sent"]["name"], file)
        self._running = {**self._running, "name": work["sent"]["name"]}
        result = self._send(client, work)
        if now and asdict(now) != work["sent"]:
            result["notes"].append(FILE_CHANGED)
        return result

    def _send(self, client: MitacClient, work: dict) -> dict:
        try:
            return Making(self._place(client), client, work, self._sleep).run()
        except MitacError as error:
            raise explain(client, work["space_id"], error)

    # --- checks

    def _place(self, client: MitacClient) -> Place:
        return Place(client.base, client.email or "", self._root)

    def _agents(self) -> dict | None:
        """The agent 名單, or None for a new project."""
        agents = agent_list.load(self._root / "agents.json")
        if agents is None and self._old_project():
            raise Stop("old_project")
        return agents

    def _check_name(self, agents: dict | None, name: str, own_file: str | None = None) -> None:
        """No other agent of the 名單 or of agents/ has this name. One in agents/ is maybe not on the platform yet."""
        taken = {other for agent in (agents["agents"] if agents else [])
                 for other in (agent["name"], *agent.get("other_names", []))}
        for path in agent_files.md_files(self._root):   # not read_all: it hides two files with the same name
            settings = agent_files.read_one(path).settings
            if settings and path.stem != own_file:
                taken.add(settings.name)
        if name in taken:
            raise name_taken(name)

    def _half_done(self, place: Place, agents: dict | None, file: str | None) -> dict:
        """The half-done 建立 of this computer, account and Space. Nobody else can go on with it."""
        if not isinstance(file, str) or agent_files.file_name_problem(file):
            raise Stop("no_such_file", "agents/ 裡沒有這個檔案。")
        work = agent_files.find_work(place, file)
        if work is None:
            if agent_files.read_record(self._root, file) is None \
                    and not agent_files.settings_path(self._root, file).exists():
                raise Stop("no_such_file", f"agents/ 裡沒有 {file}.md。")
            raise not_ready_yet("更新 agent，和接著做不是在這裡建立的 agent")
        if work.get("kind") != "make":
            raise not_ready_yet("修改和刪除")
        if agents is not None and work.get("space_id") != agents["space_id"]:
            raise not_ready_yet("換 Space")
        return work

    def _done(self, place: Place, agents: dict | None, file: str) -> dict | None:
        """The result when nothing is left to do, for example after a second press of 繼續."""
        if agents is None or agent_files.file_name_problem(file) or agent_files.find_work(place, file):
            return None
        record = agent_files.read_record(self._root, file)
        now = agent_files.read_one(agent_files.settings_path(self._root, file)).settings
        if record is None or now is None or record["tools_waiting"] or record["space_id"] != agents["space_id"] \
                or not agent_files.find_made(place, record["space_id"], file) \
                or file not in agent_files.made_here(self._root, agents) \
                or any(record["sent"][key] != value for key, value in asdict(now).items()):
            return None
        return success(file, record, [])


def settings_from(fields: dict) -> Settings:
    """The Agent 設定 that the student typed. Stop says what is wrong with each field."""
    texts = {key: value if isinstance(value := fields.get(key), str) else ""
             for key in ("name", "purpose", "personality", "tools")}
    settings = agent_files.clean(Settings(**{**texts, "tools": texts["tools"] or MY_TOOLS}))
    wrong = agent_files.problems(settings)
    if wrong:
        raise Stop("fields_wrong", fields=wrong)
    if settings.tools == ALL_TOOLS:
        raise not_ready_yet(f"「{ALL_TOOLS}」")
    return settings


def platform_name(file: str) -> str:
    return f"{file}_" + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(8))


def success(file: str, record: dict, notes: list[str]) -> dict:
    return {"ok": True, "file": file, "name": record["sent"]["name"], "space_id": record["space_id"],
            "agent_id": record["agent_id"], "app_id": record["app_id"], "notes": notes}


def default_model(client: MitacClient, space_id: int) -> tuple[int, str]:
    """The default provider and model of the Space. Without them a new agent cannot answer (section 6.5)."""
    for last in (False, True):
        try:
            space = client.get_space(space_id)
            break
        except ForbiddenError as error:
            raise Stop("space_no_access", details=error.details)
        except NotFoundError as error:
            raise Stop("space_gone", details=error.details)
        except (AuthError, TooManyError) as error:
            raise explain(client, space_id, error)
        except MitacError as error:
            if last:
                raise Stop("model_unknown", details=error.details)
    provider, model = space.get("default_llm_provider_id"), space.get("default_llm_model_name")
    if not provider or not model:
        name = f"是「{space['name']}」，編號 {space_id}" if space.get("name") else f"的編號是 {space_id}"
        raise Stop("no_model", f"{MESSAGES['no_model']}Space {name}。")   # the student tells it to the teacher
    return provider, model


class Making:
    """One 建立 on the platform, from the start or from the place where the last one stopped (section 6.2).

    It writes each step to the half-done work. A MitacError or a Stop ends it, and the work stays."""

    def __init__(self, place: Place, client: MitacClient, work: dict, sleep: Callable[[float], None]):
        self._place, self._client, self._work, self._sleep = place, client, work, sleep
        self._space: int = work["space_id"]
        self._sent: dict = work["sent"]
        self._description = f"{self._sent['name']}：{self._sent['purpose']}"
        self._notes: list[str] = []
        self._details: dict | None = None   # why the tools are not there, from the platform

    def run(self) -> dict:
        self._model = default_model(self._client, self._space)
        mcp_id, reason = self._find_tools()
        if "tools_before" not in self._work:   # else it says which vans-mcp this work sent to the agent
            self._save(mcp_id=mcp_id, tool_names=MY_TOOL_NAMES if mcp_id is not None else [])
        self._make_agent()
        self._make_app()
        self._attach()
        agent = self._read_agent()
        self._compare(agent)
        if self._sent_tools_before(agent):   # look at them, also when the tool list cannot be read now
            mcp_id, reason, self._details = self._work["mcp_id"], None, None
        connected = mcp_id is not None and self._add_tools(agent, mcp_id)
        if reason:
            self._notes.append(reason)
        if self._work.get("model_written"):
            self._notes.append(MODEL_WRITTEN)
        # TOOLS_UNCLEAR: a person connected vans-mcp on the platform, so nothing waits.
        waiting = not connected and TOOLS_UNCLEAR not in self._notes
        record = self._record(agent, mcp_id if connected else None, waiting)
        self._write(record)
        result = success(self._work["file"], record, self._notes)
        return {**result, "details": self._details} if self._details else result

    def _save(self, **changes) -> None:
        self._work.update(changes)
        agent_files.put_work(self._place, self._work)

    # --- the agent and the App

    def _make_agent(self) -> None:
        number = self._work.get("agent_id")
        if number is not None:
            try:
                if self._client.get_agent(self._space, number, MAKE_AGENT).get("name") != self._work["platform_name"]:
                    raise cannot_match(self._work["platform_name"])
                return
            except NotFoundError:   # somebody deleted it. _make_once looks for it once more before a new one
                self._save(agent_id=None)
        self._make_once("agent", "platform_name", self._post_agent, self._find_agent)

    def _post_agent(self) -> int:
        def post(*model) -> int:
            return self._client.create_agent(self._space, self._work["platform_name"], self._description,
                                             self._sent["personality"], *model)
        if not self._work.get("model_written"):
            try:
                return post()
            except MitacError as error:
                if error.status not in (400, 422):
                    raise
            self._save(model_written=True)   # maybe the platform does not accept an agent with no model
        try:
            return post(*self._model)
        except MitacError as error:
            if is_refusal(error):
                self._save(model_written=False)
            raise

    def _find_agent(self) -> int | None:
        name = self._work["platform_name"]
        found = [item for item in self._client.list_agents(self._space, name) if item["name"] == name]
        if not found:
            return None
        if len(found) == 1:
            agent = self._client.get_agent(self._space, found[0]["id"], MAKE_AGENT)
            if not self._different(agent):
                return agent["id"]
        raise cannot_match(name)

    def _make_app(self) -> None:
        if self._work.get("app_id") is not None:
            try:
                self._client.get_app(self._space, self._work["app_id"], MAKE_APP)
                return
            except NotFoundError:
                self._save(app_id=None)
        if not self._work.get("app_name"):
            self._save(app_name=self._work["platform_name"])
        self._make_once("app", "app_name", lambda: self._client.create_app(
            self._space, self._work["app_name"], self._description), self._find_app)

    def _find_app(self) -> int | None:
        name = self._work["app_name"]
        found = [item for item in self._client.list_apps(self._space, name=name, step=MAKE_APP) if item["name"] == name]
        if not found:
            return None
        if len(found) == 1:
            app = self._client.get_app(self._space, found[0]["id"], MAKE_APP)
            if app.get("parent_agent_id") in (None, self._work["agent_id"]) \
                    and same_text(app.get("description") or "", self._description):
                return app["id"]
        raise cannot_match(name)

    def _make_once(self, kind: str, name_key: str, post: Callable[[], int], find: Callable[[], int | None]) -> None:
        """POST, but first look for the result of an older POST that maybe worked. So there is never a second one."""
        asked = f"{kind}_asked"
        asked_before = bool(self._work.get(asked))
        number = find() if asked_before else None
        tries = 0
        while number is None:
            tries += 1
            self._save(**{asked: True})
            try:
                number = post()
            except NO_ANSWER as error:
                number = self._look_twice(find, error)
            except MitacError as error:
                if error.status == 409:
                    try:
                        number = find()
                    except Stop:
                        if asked_before:
                            raise
                    if number is None:
                        if asked_before or tries == NAME_TRIES:   # another name could make a second one
                            raise cannot_match(self._work[name_key])
                        self._save(**{name_key: platform_name(self._work["file"])})
                    continue
                if is_refusal(error):   # surely not made
                    self._save(**{asked: asked_before})
                raise
        self._save(**{f"{kind}_id": number})

    def _look_twice(self, find: Callable[[], int | bool | None], error: MitacError):
        """What find() gives after a call with no answer. Stop when nobody can tell if the platform did it."""
        try:
            found = find()
            if not found:
                self._sleep(LOOK_AGAIN_SECONDS)
                found = find()
        except AuthError:
            raise
        except MitacError as second:
            raise Stop("not_sure", details=second.details)
        if not found:
            raise Stop("not_sure", details=error.details)
        return found

    def _is_attached(self) -> bool:
        parent = self._client.get_app(self._space, self._work["app_id"], ATTACH).get("parent_agent_id")
        if parent not in (None, self._work["agent_id"]):
            raise cannot_match(self._work["app_name"])
        return parent is not None

    def _attach(self) -> None:
        if self._is_attached():
            return
        for last in (False, True):
            try:
                self._client.attach_agent(self._space, self._work["app_id"], self._work["agent_id"])
                return
            except NO_ANSWER as error:
                self._look_twice(self._is_attached, error)
                return
            except MitacError as error:
                if error.status != 400:
                    raise
                if last:
                    raise Stop("agent_unhealthy", details=error.details)
            self._write_model()

    def _write_model(self) -> None:
        """This work made the agent, and it has no tools yet. No other PUT can have the model."""
        self._save(model_written=True)
        try:
            self._client.update_agent(self._space, self._work["agent_id"], ATTACH,
                                      provider_id=self._model[0], model_name=self._model[1])
        except NetworkError as error:
            raise Stop("not_sure", details=error.details)
        except MitacError as error:
            if is_refusal(error):
                self._save(model_written=False)
            raise

    # --- read back (section 6.6)

    def _read_agent(self, **more) -> dict:
        try:
            return self._client.get_agent(self._space, self._work["agent_id"], **more)
        except AuthError:
            raise
        except MitacError as error:
            raise Stop("not_sure", details=error.details)

    def _different(self, agent: dict) -> list[str]:
        """The fields that are not the same as what VCStage sent."""
        return [title for title, key, sent in (("名字和用途", "description", self._description),
                                               ("個性", "instruction", self._sent["personality"]))
                if not same_text(agent.get(key) or "", sent)]

    def _compare(self, agent: dict) -> None:
        if not (agent.get("description") or "").strip() or not (agent.get("instruction") or "").strip():
            raise Stop("not_applied")   # empty, as before the POST
        different = self._different(agent)
        if different:
            self._notes.append(f"平台存的和你寫的不完全一樣：{'、'.join(different)}。")

    # --- the tools (section 6.4). A problem here is a note: the agent can chat already

    def _find_tools(self) -> tuple[int | None, str | None]:
        """The vans-mcp to connect, or why there is none. Only when this account can use 我的工具 now."""
        try:
            mcp_id = find_vans_mcp(self._client, self._space, self._work.get("mcp_id"))
            if mcp_id is None:
                return None, NO_VANS_MCP
            names = self._client.list_mcp_tools(self._space, mcp_id)
        except AuthError:
            raise
        except MitacError as error:
            if error.status == 428:
                return None, NOT_AUTHORIZED
            self._details = error.details
            return None, TOOLS_UNREACHABLE
        return (mcp_id, None) if set(MY_TOOL_NAMES) <= set(names) else (None, NOT_OPEN)

    def _sent_tools_before(self, agent: dict) -> bool:
        """Did an earlier try of this work send 我的工具, and are they still in the agent or did they break it?"""
        return "tools_before" in self._work and (
            bool(self._work.get("tools_refused")) or has_my_tools(agent.get("tools") or {}, self._work["mcp_id"]))

    def _add_tools(self, agent: dict, mcp_id: int) -> bool:
        """Connect 我的工具. True when the agent has it."""
        before = agent.get("tools") or {}
        if self._work.get("tools_refused"):   # an earlier try broke the agent
            return self._take_out(mcp_id, before)
        merged = with_my_tools(before, mcp_id)
        if merged is None:
            self._notes.append(TOOLS_UNCLEAR)
            return False
        if merged != before:
            is_new = not any(entry.get("mcp_id") == mcp_id for entry in before.get("mcps") or [])
            self._save(mcp_id=mcp_id, tool_names=MY_TOOL_NAMES, tools_before=before, made_mcp_entry=is_new)
            problem = self._put_tools(merged)
            after = self._read_tools()
            lost = lost_tools(before, after)
            if lost:
                self._put_tools(before)
                after = self._read_tools()
                still = lost_tools(before, after)
                self._notes.append(f"接上工具時，平台少了它原來的工具：{'、'.join(lost)}。" + (
                    f"現在還少：{'、'.join(still)}。請到 Agent Builder 加回去。" if still else "VCStage 已經放回去了。"))
            if not has_my_tools(after, mcp_id):
                self._details = problem.details if problem else None
                self._notes.append(TOOLS_UNREACHABLE if problem else TOOLS_NOT_STORED)
                return False
        try:
            if self._client.agent_is_healthy(self._space, self._work["agent_id"]):
                return True
        except AuthError:
            raise
        except MitacError:
            self._notes.append(HEALTH_UNKNOWN)
            return True
        self._save(tools_refused=True)
        return self._take_out(mcp_id, merged)

    def _take_out(self, mcp_id: int, now: dict) -> bool:
        """Put back the tools from before 我的工具, because with it the agent cannot chat. It gives False."""
        if has_my_tools(now, mcp_id):
            self._put_tools(self._work.get("tools_before") or {})
            if has_my_tools(self._read_tools(), mcp_id):
                raise Stop("tools_stuck")
        self._notes.append(TOOLS_TAKEN_OUT)
        return False

    def _read_tools(self) -> dict:
        return self._read_agent(step=ADD_TOOLS).get("tools") or {}

    def _put_tools(self, tools: dict) -> MitacError | None:
        """Send all the tools. It gives the error: the caller reads the agent to see what the platform did."""
        try:   # mcps is always there: a PUT with no list could change nothing
            self._client.update_agent(self._space, self._work["agent_id"], ADD_TOOLS, tools={"mcps": [], **tools})
        except AuthError:
            raise
        except MitacError as error:
            return error
        return None

    # --- the files of the project

    def _record(self, agent: dict, mcp_id: int | None, waiting: bool) -> dict:
        work = self._work
        return {
            "version": agent_files.RECORD_VERSION, "space_id": self._space, "agent_id": work["agent_id"],
            "platform_name": work["platform_name"], "app_id": work["app_id"], "sent": self._sent,
            **({"app_name": work["app_name"]} if work["app_name"] != work["platform_name"] else {}),
            "platform": {"description": agent["description"], "instruction": agent["instruction"]},
            "mcp_id": mcp_id, "tool_names": MY_TOOL_NAMES if mcp_id is not None else [],
            "made_mcp_entry": mcp_id is not None and bool(work.get("made_mcp_entry")), "tools_waiting": waiting,
        }

    def _write(self, record: dict) -> None:
        """The work goes last: until then the next press writes the rest."""
        root, file = self._place.root, self._work["file"]
        parents = self._parents(agent_list.load(root / "agents.json"))
        agent_files.write_record(root, file, record)
        agent_list.update(root / "agents.json", lambda agents: with_agent(agents, record, parents))
        agent_files.put_made(self._place, file, record)
        agent_files.remove_work(self._place, file)

    def _parents(self, agents: dict | None) -> dict[int, dict]:
        """The agents of the old entries that have only an App: {app_id: its new fields} (section 2.5).

        A problem here stops nothing: the next write of the 名單 tries again."""
        found: dict[int, dict] = {}
        for entry in agents["agents"] if agents and agents["space_id"] == self._space else []:
            if entry["app_id"] is None or entry.get("agent_id") is not None:
                continue
            try:
                parent = self._client.parent_agent(self._space, entry["app_id"])
            except (AuthError, NetworkError, TooManyError):
                break   # the next ones would fail too, and the student waits
            except MitacError:
                continue
            if isinstance(parent.get("name"), str):
                found[entry["app_id"]] = {"agent_id": parent["id"], "agent_name": parent["name"]}
        return found


def with_agent(agents: dict | None, record: dict, parents: dict[int, dict]) -> dict:
    """The agent 名單 with the agent of the record. Only the first agent of a new 名單 is also the default."""
    new = agent_files.list_entry(record)
    if agents is None:
        return {"space_id": record["space_id"], "default": new["name"], "agents": [new]}
    if agents["space_id"] != record["space_id"]:   # it changed during the work
        raise Stop("not_ready_yet", "這個還沒做好：換 Space。agent 名單沒有改。")
    entries, is_there = [], False
    for entry in agents["agents"]:
        if entry.get("agent_id") == new["agent_id"]:
            entry, is_there = {**entry, **new}, True
        elif new["name"] in (entry["name"], *entry.get("other_names", [])):
            raise name_taken(new["name"])
        elif entry.get("agent_id") is None and entry["app_id"] in parents:
            entry = {**entry, **parents[entry["app_id"]]}
        entries.append(entry)
    return {**agents, "agents": entries if is_there else [*entries, new]}


def is_refusal(error: MitacError) -> bool:
    """The platform answered that it did not do it."""
    return error.status is not None and 400 <= error.status < 500


def host_of(url) -> str | None:
    try:
        return urlsplit(url).hostname if isinstance(url, str) else None
    except ValueError:
        return None


def find_vans_mcp(client: MitacClient, space_id: int, used: int | None = None) -> int | None:
    """The vans-mcp of the Space, or None. Of several: the used one, then one that this account authorized, then the
    lowest number (section 6.4)."""
    numbers = sorted(server["id"] for server in client.list_mcp_servers(space_id)
                     if host_of(server.get("url")) == VANS_MCP_HOST)
    if not numbers or used in numbers:
        return used if numbers else None
    if len(numbers) == 1:
        return numbers[0]
    items = client.list_connectable(space_id).get("mcp") or []
    connected = {item.get("server_id") for item in items if isinstance(item, dict) and item.get("connected")}
    return next((number for number in numbers if number in connected), numbers[0])


def with_my_tools(tools: dict, mcp_id: int) -> dict | None:
    """The tools of an agent with 我的工具 added, and all the other ones as they are.

    None when its vans-mcp does not say which tools it has: that can mean all of them, or none."""
    entries = tools.get("mcps") or []
    mine = next((entry for entry in entries if entry.get("mcp_id") == mcp_id), None)
    if mine is None:
        return {**tools, "mcps": [*entries, {"mcp_id": mcp_id, "tool_filter": list(MY_TOOL_NAMES)}]}
    names = mine.get("tool_filter")
    if not names:
        return None
    new = {**mine, "tool_filter": [*names, *(name for name in MY_TOOL_NAMES if name not in names)]}
    return {**tools, "mcps": [new if entry is mine else entry for entry in entries]}


def has_my_tools(tools: dict, mcp_id: int) -> bool:
    return any(entry.get("mcp_id") == mcp_id and set(MY_TOOL_NAMES) <= set(entry.get("tool_filter") or [])
               for entry in tools.get("mcps") or [])


def lost_tools(before: dict, after: dict) -> list[str]:
    """What the agent had before and has no more, as text for the student."""
    lost = []
    for kind, items in before.items():
        left = after.get(kind) or []
        if not isinstance(items, list) or not isinstance(left, list):
            if items and items != left:
                lost.append(kind)
            continue
        for item in items:
            if kind == "mcps":
                same = next((entry for entry in left if entry.get("mcp_id") == item.get("mcp_id")), None)
                names = item.get("tool_filter") or []
                if same is None:
                    lost += names or [f"MCP {item.get('mcp_id')}"]
                elif same.get("tool_filter"):
                    lost += [name for name in names if name not in same["tool_filter"]]
            elif item not in left:
                lost.append(str(item.get("name") or kind) if isinstance(item, dict) else f"{kind} {item}")
    return lost
