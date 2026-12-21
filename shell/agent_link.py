"""接上: a name that a page writes gets an agent of the Space (docs/design/make-agent.md, sections 3.2, 7.7 and 11.6).

It changes only agents.json. No agent on the platform gets a PUT, and the name in the page stays.

    plan()       the window for the buttons 從 Space 選一個, 換一個 agent, 是同一個 and 準備好 (agent_ready.py)
    connect()    the choice of the student in that window
    use()        the rules for the command use, with no window. MustAsk says which window the student must see
"""

from __future__ import annotations

from dataclasses import asdict

from . import agent_files, agent_list, agent_ready, project_agents_list, space_agents
from .agent_work import Asked, Desk, Plan, Stop, name_taken, not_ready_yet, parents_of, stops
from .chat_partner import same_agent
from .mitac import ForbiddenError, MitacError, NotFoundError

OLD_CHATS = "以前的對話不會跟過來。"
SAME_NAMES = "名單和平台的名字已經一樣了。請關掉視窗，再看一次清單。"


class MustAsk(Stop):
    """use() changed nothing, because only the student can decide. window: what to open, for ProjectAgents.plan()."""

    def __init__(self, asked: Asked):
        super().__init__("waiting", "要由學生選。")
        self.window = {"do": "connect", **{key: value for key, value in asdict(asked).items() if value is not None}}

    def result(self, file: str | None) -> dict:
        return {**super().result(file), "window": self.window}


# --- the windows


def plan(desk: Desk, _file: str | None) -> Plan:
    """asked.name: the name of a row. asked.agent_id: an agent of the Space, with a name or, for 和它聊, without one."""
    asked, agents = desk.asked, the_list(desk)
    if asked.want == "replace":   # the student must read first that another agent has the name (section 7.4)
        raise not_ready_yet("名字已經有人用時，換成新的")
    entry = free_entry(desk, agents, asked.name) if asked.name else None
    if asked.agent_id is not None:
        return agent_ready.plan(desk, agents, asked.agent_id, asked.name, connect)
    if entry is None and not asked.name:
        raise Stop("no_such_agent", "這個專案沒有這個 agent 了。請關掉視窗，再看一次清單。")
    if asked.want == "same" and entry and entry["app_id"] is not None:
        return plan_same(desk, agents, entry)
    if asked.want == "ready" and entry and entry.get("agent_id") is not None:
        return agent_ready.plan(desk, agents, entry["agent_id"], entry["name"], connect)
    return plan_choose(desk, agents, asked.name.strip(), entry)


def plan_choose(desk: Desk, agents: dict, name: str, entry: dict | None) -> Plan:
    space = agents["space_id"]
    with stops(desk.client, space):
        found = space_agents.read_space(desk.client, space)
    used = project_agents_list.from_files(desk.place, agents, desk.pages())
    work = [item for item in agent_files.all_work(desk.place) if item.get("space_id") == space]
    notes = [text for text, fits in ((space_agents.ONLY_CHAT, found.limited), (space_agents.NOT_ALL, found.more)) if fits]
    return Plan("choose", {"name": name, "replaces": bool(entry) and entry["app_id"] is not None, "notes": notes,
                           **space_agents.choices(found, used, work, name)},
                {"use": lambda desk, plan, given: connect(desk, plan.name, given.get("agent_id"), given.get("app_id"))},
                do="connect", kind="connect", place=desk.place, name=name)


def plan_same(desk: Desk, agents: dict, entry: dict) -> Plan:
    before, now = names_on_platform(desk, agents, entry)
    if before == now:
        raise Stop("already_same", SAME_NAMES)
    return Plan("same", {"name": entry["name"], "before": before, "now": now},
                {"same": lambda desk, plan, _given: confirm_same(desk, plan)},
                do="connect", kind="connect", place=desk.place, name=entry["name"], seen={"now": now})


def names_on_platform(desk: Desk, agents: dict, entry: dict) -> tuple[str, str]:
    """The name in the 名單, and the one on the platform now. An old 名單 has only the name of the App."""
    client, space = desk.client, agents["space_id"]
    with stops(client, space):
        try:
            if entry.get("agent_name") and entry.get("agent_id") is not None:
                return entry["agent_name"], client.get_agent(space, entry["agent_id"])["name"]
            return entry["app_name"], client.get_app(space, entry["app_id"])["name"]
        except KeyError:
            raise Stop("platform_error", "平台回傳的格式不對。請等一下再試一次。")
        except NotFoundError as error:
            raise gone(error)


# --- what a press does


def connect(desk: Desk, name: str, agent_id: int | None, app_id: int | None = None) -> dict:
    """The pages that write this name ask this agent from now on. app_id: only when nobody knows the agent."""
    agents = the_list(desk)
    before = free_entry(desk, agents, name)
    new = find_entry(desk, agents, agent_id, app_id)
    if new is None:
        raise Stop("not_prepared", "它還不能聊天，要先準備好。請再選一次。")
    write(desk, agents, name, new, rename=False)
    moved = bool(before) and before["app_id"] not in (None, new["app_id"]) \
        and before.get("agent_id") is not None and before["agent_id"] == new["agent_id"]
    return connected(agents, name, new, [OLD_CHATS] if moved else [])


def confirm_same(desk: Desk, plan: Plan) -> dict:
    """是同一個: only the names of the platform in the 名單 change."""
    agents = the_list(desk)
    entry = free_entry(desk, agents, plan.name)
    if entry is None or entry["app_id"] is None:
        raise Stop("plan_old")
    if names_on_platform(desk, agents, entry)[1] != plan.seen["now"]:
        raise Stop("plan_old")
    field = "agent_name" if entry.get("agent_name") and entry.get("agent_id") is not None else "app_name"

    def change(now: dict | None) -> dict:
        check_space(now, agents["space_id"])
        return {**now, "agents": [{**one, field: plan.seen["now"]} if one["name"] == plan.name and same_agent(one, entry)
                                  else one for one in now["agents"]]}
    agent_list.update(desk.root / "agents.json", change)
    return connected(agents, plan.name, {**entry, "agent_id": entry.get("agent_id")}, [])


def use(desk: Desk, agent_id: int, name: str) -> dict:
    """接上 for the Coding Agent (section 5.1): only when there is nothing to choose, and it changes only the 名單.

    An agent that is connected already gets the new name, and its old one goes to other_names."""
    agents, name = the_list(desk), name.strip()
    file = made_file(desk, agents, agent_id)
    if file:
        raise Stop("made_here", f"它是這個專案做的。要換名字，請改 agents/{file}.md。")
    owner = agent_list.find(agents, name)
    if owner is None:
        check_new_name(desk, name)
    new = find_entry(desk, agents, agent_id, None)
    if new is None:
        raise MustAsk(Asked(name, agent_id))
    if owner and owner["app_id"] is not None and not same_agent(owner, new):
        if owner in agent_files.made_here(desk.root, agents).values():
            raise name_taken(name)
        found = desk.pages()
        if owner["name"] == name or name in found.names or name in found.unloaded or found.maybe(name):
            raise MustAsk(Asked(name, agent_id, "replace"))
    write(desk, agents, name, new, rename=True)
    return connected(agents, name, new, [])


def connected(agents: dict, name: str, new: dict, notes: list[str]) -> dict:
    return {"ok": True, "file": None, "name": name, "space_id": agents["space_id"], "agent_id": new["agent_id"],
            "app_id": new["app_id"], "notes": notes}


# --- the rules


def the_list(desk: Desk) -> dict:
    agents = desk.agents()
    if agents is None:
        raise Stop("not_ready_yet", "這個還沒做好：還沒有 agent 名單時，從 Space 選一個。"
                                    "請先在第 2 步選好 agent，按一次「儲存」。什麼都沒有改。")
    return agents


def check_space(agents: dict | None, space_id: int) -> None:
    if agents is None or agents["space_id"] != space_id:   # it changed since the student saw it
        raise Stop("plan_old")


def check_new_name(desk: Desk, name: str) -> None:
    problem = agent_files.name_problem(name)
    if problem:
        raise Stop("refused", problem)
    desk.check_file_names(name)


def free_entry(desk: Desk, agents: dict, name: str) -> dict | None:
    """The entry that has this name now, or None. Stop when the name cannot get another agent here."""
    entry = agent_list.find(agents, name)
    if entry is None:
        check_new_name(desk, name.strip())
    elif entry in agent_files.made_here(desk.root, agents).values():
        raise name_taken(name)
    elif entry["name"] != name.strip():
        raise not_ready_yet(f"「{name}」是「{entry['name']}」的另一個名字時，換成別的 agent")
    return entry


def made_file(desk: Desk, agents: dict, agent_id: int) -> str | None:
    """The Agent 設定 of this agent, when this project made it."""
    return next((file for file, record in agent_files.read_records(desk.root).items() if isinstance(record, dict)
                 and (record["space_id"], record["agent_id"]) == (agents["space_id"], agent_id)), None)


def gone(error: MitacError) -> Stop:
    return Stop("no_such_agent", "平台上找不到它，可能剛剛被刪掉了。請關掉視窗，再選一個。", error.details)


def find_entry(desk: Desk, agents: dict, agent_id: int | None, app_id: int | None) -> dict | None:
    """The new fields for the 名單, as the platform says now. None: it cannot chat yet."""
    client, space = desk.client, agents["space_id"]
    known = {entry["app_id"] for entry in agents["agents"]}
    with stops(client, space):
        if agent_id is None:
            app = next((app for app in client.list_apps(space) if app["id"] == app_id), None)
            if app is None:
                raise Stop("no_such_agent", "找不到你選的那一個。請再選一次。")
            agent_id = app.get("parent_agent_id")
        else:
            app = space_agents.app_of(client, space, agent_id, known)
        agent = None
        if agent_id is not None:
            try:
                agent = client.get_agent(space, agent_id)
            except NotFoundError as error:
                raise gone(error)
            except ForbiddenError:   # it can chat, but this account cannot read it
                if app is None:
                    raise
    if app is None:
        return None
    return {"purpose": space_agents.names_of(agent or app)[1], "app_id": app["id"], "app_name": app["name"],
            "agent_id": agent_id, **({"agent_name": agent["name"]} if agent else {})}


def write(desk: Desk, agents: dict, name: str, new: dict, rename: bool) -> None:
    parents = parents_of(desk.client, agents["space_id"], agents)

    def change(now: dict | None) -> dict:
        check_space(now, agents["space_id"])
        return with_connected(now, name.strip(), new, parents, rename)
    agent_list.update(desk.root / "agents.json", change)


def with_connected(agents: dict, name: str, new: dict, parents: dict[int, dict], rename: bool = False) -> dict:
    """The agent 名單 in which this name means the agent new. One agent has only one entry.

    When new is in the 名單 already, the name becomes one of its other names. rename: the entry gets the name, and its
    old one becomes the other name. parents: agent_work.parents_of()."""
    entries = [{**entry, **parents.get(entry["app_id"], {})} if entry.get("agent_id") is None else entry
               for entry in agents["agents"]]
    place = next((number for number, entry in enumerate(entries) if entry["name"] == name), None)
    same = next((number for number, entry in enumerate(entries) if same_agent(entry, new)), None)
    for number, entry in enumerate(entries):   # the name means only one agent
        if number != same and name in entry.get("other_names", []):
            entries[number] = with_other_names(entry, [one for one in entry["other_names"] if one != name])
    default = agents["default"]
    if same is None:
        old = entries[place] if place is not None else {}
        old_fields = {key: value for key, value in old.items() if key not in agent_list.AGENT_FIELDS}
        entry = {**old_fields, **new, "name": name, "purpose": new["purpose"] or old.get("purpose", "")}
        entries = [*entries, entry] if place is None else [entry if number == place else one
                                                           for number, one in enumerate(entries)]
    else:
        mine, old = entries[same], entries[place] if place not in (None, same) else {}
        last_name = name if rename else mine["name"]
        others = [mine["name"], *mine.get("other_names", []), name, *old.get("other_names", [])]
        numbers = {key: value for key, value in new.items() if key != "purpose" and value is not None}
        entries[same] = with_other_names({**mine, **numbers, "name": last_name},
                                         [one for one in dict.fromkeys(others) if one != last_name])
        if default in (mine["name"], old.get("name")):
            default = last_name
        if old:
            del entries[place]
    return {**agents, "default": default, "agents": entries}


def with_other_names(entry: dict, names: list[str]) -> dict:
    """The entry with these other names. Without one the field is not there."""
    return {**{key: value for key, value in entry.items() if key != "other_names"}, **({"other_names": names} if names else {})}
