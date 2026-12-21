"""建立 an agent, and 繼續 after an interruption (docs/design/make-agent.md, sections 6.2, 6.4 and 6.5).

make() writes the Agent 設定 and half-done work (.vcstage/made-agents.json) before it asks the platform for anything.
The work has the name of the agent on the platform. So after an interruption, resume() finds what is already there
and does not make a second one. Nothing here changes or deletes an agent that this work did not make.
"""

from __future__ import annotations

import secrets
import string
from dataclasses import asdict
from typing import Callable

from . import agent_files
from .agent_files import ALL_TOOLS, Place, same_text
from .agent_tools import (HEALTH_UNKNOWN, MY_TOOL_NAMES, NO_VANS_MCP, NOT_AUTHORIZED, NOT_OPEN, TOOLS_NOT_STORED,
                          TOOLS_TAKEN_OUT, TOOLS_UNCLEAR, TOOLS_UNREACHABLE, find_vans_mcp, has_my_tools, lost_tools,
                          with_my_tools)
from .agent_work import (Desk, Plan, Stop, cannot_match, check_file_name, default_model, explain, no_such_file,
                         not_ready_yet, settings_from, success, write_agent)
from .mitac import AuthError, BadAnswerError, MitacClient, MitacError, NetworkError, NotFoundError
from .platform_errors import ADD_TOOLS, ATTACH, MAKE_AGENT, MAKE_APP

LOOK_AGAIN_SECONDS = 5.0   # after a call with no answer, the platform can need a moment to finish it
NAME_TRIES = 4             # the first name on the platform, and at most 3 other ones
NO_ANSWER = (NetworkError, BadAnswerError)   # nobody knows if the platform did it
MODEL_WRITTEN = "平台要寫明模型，所以寫了現在的預設。老師以後換模型時，它不會跟著換。"
FILE_CHANGED = "Agent 設定在中斷以後改過。平台上是改以前的內容。請按「看差別並更新」。"


# --- the plans


def plan_create(desk: Desk, _file: str | None) -> Plan:
    def plan(space_id: int | None, spaces: list[dict]) -> Plan:
        return Plan("create", {"space_id": space_id, "spaces": spaces},
                    {"make": lambda desk, _plan, given: make(desk, given.get("fields") or {}, given.get("space_id"))},
                    do="create", kind="make", place=desk.place)
    return plan(*space_to_use(desk, desk.agents()))


def plan_written(desk: Desk, file: str) -> Plan:
    """看內容並建立: the file is there, for example from the Coding Agent, and VCStage never sent it."""
    found, agents = written_file(desk, file), desk.agents()
    name = found.settings.name
    desk.check_name(agents, name, file)
    space_id, spaces = space_to_use(desk, agents)
    return Plan("review", {"file": file, "name": name, "fields": asdict(found.settings), "before": None,
                           "space_id": space_id, "spaces": spaces},
                {"send": make_written}, do="send", kind="make", place=desk.place, file=file, name=name,
                seen={"file": found.version})


def written_file(desk: Desk, file: str) -> agent_files.AgentFile:
    """An Agent 設定 that VCStage can send as it is."""
    found = agent_files.read_all(desk.root).get(file)
    if found is None:
        raise no_such_file(file)
    if found.settings is None:
        raise Stop("file_broken", f"{file}.md 不能用：{found.problem}")
    if found.settings.tools == ALL_TOOLS:
        raise not_ready_yet(f"「{ALL_TOOLS}」")
    return found


def space_to_use(desk: Desk, agents: dict | None) -> tuple[int | None, list[dict]]:
    """The Space of the 名單. Without a 名單: None, and the Spaces that the student can choose."""
    if agents is not None:
        default_model(desk.client, agents["space_id"])
        return agents["space_id"], []
    try:
        return None, [{"id": space["id"], "name": space.get("name") or f"#{space['id']}"}
                      for space in desk.client.list_spaces()]
    except MitacError as error:
        raise explain(desk.client, None, error)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise Stop("platform_error", "平台回傳的 Space 清單格式不對。請等一下再試一次。")


def plan_resume(desk: Desk, file: str) -> Plan:
    """繼續: the row is half done."""
    work = half_done(desk.root, desk.place, desk.agents(), file)
    message = "agent 已經在 Agent Builder 建好了。接下來會讓它可以聊天，再放進 agent 名單。" if work.get("agent_id") \
        else "會在 Agent Builder 建立它，再放進 agent 名單。"
    return Plan("continue", {"file": file, "name": work["sent"]["name"], "message": message},
                {"go_on": lambda desk, plan, _given: resume(desk, plan.file)},
                do="send", kind="make", place=desk.place, file=file, name=work["sent"]["name"])


# --- 建立 and 繼續


def make(desk: Desk, fields: dict, space_id: int | None = None) -> dict:
    """建立. space_id: the Space that the student chose, when the project has no agent 名單 yet."""
    place, settings = desk.place, settings_from(fields)
    desk.tell(name=settings.name)
    space_id = chosen_space(desk, desk.agents(), space_id, settings.name)
    file = agent_files.create(desk.root, settings)
    work = new_work(file, space_id, settings)
    try:
        agent_files.put_work(place, work)
    except OSError:
        agent_files.settings_path(desk.root, file).unlink(missing_ok=True)   # nobody could go on with it
        raise
    desk.tell(file=file)
    return send(desk, work)


def make_written(desk: Desk, plan: Plan, given: dict) -> dict:
    """送出 of 看內容並建立. The student saw this version of the file."""
    found, place, agents = written_file(desk, plan.file), desk.place, desk.agents()
    record = agent_files.record_to_use(place, agents, plan.file, agent_files.read_record(desk.root, plan.file))
    if found.version != plan.seen["file"] or record or agent_files.find_work(place, plan.file):
        raise Stop("file_changed")   # with a 建立記錄 or half-done work, a new agent would be the second one
    space_id = chosen_space(desk, agents, given.get("space_id"), found.settings.name, plan.file)
    work = new_work(plan.file, space_id, found.settings)
    agent_files.put_work(place, work)
    return send(desk, work)


def new_work(file: str, space_id: int, settings: agent_files.Settings) -> dict:
    return {"kind": "make", "file": file, "space_id": space_id, "platform_name": platform_name(file),
            "sent": asdict(settings), "mcp_id": None, "tool_names": [], "agent_id": None, "app_id": None}


def chosen_space(desk: Desk, agents: dict | None, space_id: int | None, name: str, file: str | None = None) -> int:
    """The Space for a new agent with this name. It stops before anything is written."""
    if agents is not None:
        if space_id not in (None, agents["space_id"]):
            raise not_ready_yet("換 Space")
        space_id = agents["space_id"]
    elif space_id is None:
        raise Stop("fields_wrong", fields={"space_id": "請選一個 Space。"})
    desk.check_name(agents, name, file)
    if agents is None:   # before the file: with a wrong Space the student can still choose another one
        default_model(desk.client, space_id)
    return space_id


def resume(desk: Desk, file: str) -> dict:
    """繼續 the half-done work for agents/<file>.md."""
    place, agents = desk.place, desk.agents()
    done = already_done(desk.root, place, agents, file)
    if done:
        return done
    work = half_done(desk.root, place, agents, file)
    now = agent_files.read_one(agent_files.settings_path(desk.root, file)).settings
    if not work.get("agent_asked"):   # the platform has nothing yet, so the file of now counts
        if now:
            work["sent"] = asdict(now)
        if work["sent"]["tools"] == ALL_TOOLS:
            raise not_ready_yet(f"「{ALL_TOOLS}」")
        desk.check_name(agents, work["sent"]["name"], file)
    desk.tell(name=work["sent"]["name"])
    result = send(desk, work)
    if now and asdict(now) != work["sent"]:
        result["notes"].append(FILE_CHANGED)
    return result


def send(desk: Desk, work: dict) -> dict:
    try:
        return Making(desk.place, desk.client, work, desk.sleep).run()
    except MitacError as error:
        raise explain(desk.client, work["space_id"], error)


def half_done(root, place: Place, agents: dict | None, file: str | None) -> dict:
    """The half-done 建立 of this computer, account and Space. Nobody else can go on with it."""
    check_file_name(file)
    work = agent_files.find_work(place, file)
    if work is None:
        if agent_files.read_record(root, file) is None and not agent_files.settings_path(root, file).exists():
            raise no_such_file(file)
        raise not_ready_yet("接著做不是在這裡建立的 agent")
    if work.get("kind") != "make":
        raise not_ready_yet("刪除，和接著做另一種工作")
    if agents is not None and work.get("space_id") != agents["space_id"]:
        raise not_ready_yet("換 Space")
    return work


def already_done(root, place: Place, agents: dict | None, file: str) -> dict | None:
    """The result when nothing is left to do, for example after a second press of 繼續."""
    if agents is None or agent_files.file_name_problem(file) or agent_files.find_work(place, file):
        return None
    record = agent_files.read_record(root, file)
    now = agent_files.read_one(agent_files.settings_path(root, file)).settings
    if record is None or now is None or record["tools_waiting"] or record["space_id"] != agents["space_id"] \
            or not agent_files.find_made(place, record["space_id"], file) \
            or file not in agent_files.made_here(root, agents) \
            or any(record["sent"][key] != value for key, value in asdict(now).items()):
        return None
    return success(file, record, [])


def platform_name(file: str) -> str:
    return f"{file}_" + "".join(secrets.choice(string.ascii_lowercase + string.digits) for _ in range(8))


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
        write_agent(self._client, self._place, self._work["file"], record)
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


def is_refusal(error: MitacError) -> bool:
    """The platform answered that it did not do it."""
    return error.status is not None and 400 <= error.status < 500
