"""The order of 「這個專案在用」 in step 2, and what its title counts (docs/design/make-agent.md, section 11.2.1).

It works with the rows of project_agents_list. The browser decides only when the list takes this order.
"""

from __future__ import annotations

from collections import Counter

PROBLEMS = {"record_broken", "half_deleted", "half", "half_updated", "file_gone", "broken", "no_access", "gone",
            "other_agent", "app_gone", "not_ready", "not_chosen", "not_connected", "platform_changed", "tools_waiting",
            "not_listed"}
NOT_SENT = {"changed": "changed", "not_sent": "not_sent", "other_space": "not_sent"}   # state: what the title counts
NEEDED, PROBLEM, WAITS, USED, UNUSED = range(1, 6)


def counted_as(row: dict) -> list[str]:
    """What the title counts this row as: problem | changed | not_sent, and unused."""
    kind = "problem" if row["state"] in PROBLEMS else NOT_SENT.get(row["state"])
    return [*([kind] if kind else []), *([] if row["used"] else ["unused"])]


def counted(rows: list[dict]) -> dict[str, int]:
    return dict(Counter(count for row in rows for count in counted_as(row)))


def order_of(row: dict) -> list[int]:
    """[the group, waits or not, how many pages (less than 0)]: a lower one comes first."""
    waits = row["state"] in NOT_SENT
    group = NEEDED if row.get("needed") else PROBLEM if row["state"] in PROBLEMS else UNUSED if not row["used"] \
        else WAITS if waits else USED
    pages = {page["file"] for field in ("pages", "unnamed_pages", "maybe_pages") for page in row[field]}
    return [group, 0 if waits else 1, -len(pages)]


def ordered(rows: list[dict], needed: dict | None = None) -> list[dict]:
    """The rows in their order. Each one also gets needed, counted_as and order.

    needed: {"file", "name"} of the agent that a page needs now (page_hint.shown), or None. With the same number of pages
    the files come first, and then the numbers. The name does not count: a new name must not move the row."""
    for row in rows:
        if needed:
            row["needed"] = row["file"] == needed["file"] and (row["file"] is not None or row["name"] == needed["name"])
        row.setdefault("needed", False)
        row.update(counted_as=counted_as(row), order=order_of(row))

    def key(row: dict) -> tuple:
        number = row["agent_id"]
        return (*row["order"], row["file"] is None, row["file"] or "", number is None, number or 0)
    return sorted(rows, key=key)
