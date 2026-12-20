"""The process of one use of one of the 我的工具: python -m shell.my_tool_process <folder> (docs/adr/0006).

shell/my_tools.py starts it in the project folder. It reads request.json from <folder>, calls the function,
and writes result.json there. Files, because the tool can print and can read input.
"""

from __future__ import annotations

import json
import sys
import traceback
import types
from pathlib import Path

from .db import DbError

MAX_CHARS = 30_000   # as the other Local Tools of VansPod
MAX_ERROR_CHARS = 2_000
MAX_DEPTH = 50   # the JSON writer of the mcp package refuses data that is much deeper
CUT = "…（回傳值太長，後面沒有顯示）"


def main(folder: Path) -> None:
    request = json.loads((folder / "request.json").read_text(encoding="utf-8"))
    path = Path(request["file"])
    try:
        answer = {"result": as_data(load(path)(**request["values"]))}
    except BaseException as error:   # also sys.exit()
        answer = failure(error, path.parent)
    (folder / "result.json").write_text(json.dumps(answer), encoding="utf-8")


def load(path: Path):
    """The function of the tool. It runs the text of the file, so a cached older version is never used."""
    module = types.ModuleType(f"tools.{path.stem}")
    module.__file__ = str(path)
    module.__package__ = "tools"
    sys.modules[module.__name__] = module
    text = path.read_bytes().decode("utf-8-sig")   # as the list reads it, also with a coding line
    exec(compile(text, str(path), "exec"), module.__dict__)
    return getattr(module, path.stem)


def as_data(value):
    """The value when JSON can hold it, else its text."""
    if not isinstance(value, str):
        try:
            text = json.dumps(value, ensure_ascii=False, allow_nan=False)
            text.encode()
            if len(text) <= MAX_CHARS and depth(value) <= MAX_DEPTH:
                return value
        except (TypeError, ValueError, RecursionError):
            pass
        value = str(value)
    value = clean(value)
    return value if len(value) <= MAX_CHARS else value[:MAX_CHARS - len(CUT)] + CUT


def depth(value) -> int:
    inside = value.values() if isinstance(value, dict) else value if isinstance(value, (list, tuple)) else ()
    return 1 + max(map(depth, inside), default=0)


def clean(text: str) -> str:
    """The text without half characters (lone surrogates), which UTF-8 cannot hold."""
    return text.encode("utf-8", "replace").decode()


def failure(error: BaseException, tools: Path) -> dict:
    """What went wrong, and the last line in tools/ that ran, or the line in tools/ that Python cannot read."""
    found = {"reason": clean(reason(error))[:MAX_ERROR_CHARS], "file": None, "line": None}
    places = [(frame.f_code.co_filename, line) for frame, line in traceback.walk_tb(error.__traceback__)]
    if isinstance(error, SyntaxError) and error.filename:
        places.append((error.filename, error.lineno or 1))
    for filename, line in places:
        path = Path(filename)
        if path.is_relative_to(tools):
            found.update(file=f"tools/{path.relative_to(tools).as_posix()}", line=line)
    return found


def reason(error: BaseException) -> str:
    if isinstance(error, SystemExit):
        return "程式呼叫了 sys.exit()，所以沒有做完。"
    if isinstance(error, DbError):
        return str(error)   # Chinese, and it says how to fix the problem
    return traceback.format_exception_only(type(error), error)[-1].strip()


if __name__ == "__main__":
    main(Path(sys.argv[1]))
