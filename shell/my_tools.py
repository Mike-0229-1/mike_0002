"""我的工具: the tools of the student in tools/, one Python function in one file (docs/adr/0006).

This module holds the rules, and it knows nothing about HTTP or MCP. The doors are thin adapters on it.
It reads the text of each file and never runs it, so a broken tool cannot stop the others.
"""

from __future__ import annotations

import ast
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TYPES = {"str": "text", "int": "integer", "float": "decimal", "bool": "yes_no"}
NO_TOOLS = ("這個專案還沒有「我的工具」。請使用者在自己的電腦上對 Coding Agent（例如 Claude Code）說："
            "「先讀 tools/README.md，再幫我做一個工具：（想讓工具做的事）」。")


class Broken(Exception):
    """A tool file that cannot be used, with the line and the Chinese reason."""

    def __init__(self, line: int | None, reason: str):
        super().__init__(reason)
        self.line = line or 1   # some Python errors have no line
        self.reason = reason


@dataclass
class Value:
    """One value that the user of a tool fills in: one parameter of the function."""

    name: str
    label: str   # the Chinese label from the docstring, or the name
    type: str    # one of TYPES.values()
    required: bool


@dataclass
class MyTool:
    """One tool file, as its text describes it."""

    path: Path
    title: str   # the Chinese name from @tool, or the tool_name
    purpose: str = ""
    values: list[Value] = field(default_factory=list)
    broken: Broken | None = None

    @property
    def tool_name(self) -> str:
        return self.path.stem


def list_my_tools(root: Path = ROOT) -> dict:
    """The answer of the shared tool list_my_tools."""
    tools = [describe(tool) for tool in find_tools(root)]
    return {"ok": True, "tools": tools} if tools else {"ok": True, "tools": [], "message": NO_TOOLS}


def describe(tool: MyTool) -> dict:
    found = {
        "tool_name": tool.tool_name,
        "title": tool.title,
        "purpose": tool.purpose,
        "values": [asdict(value) for value in tool.values],
        "usable": tool.broken is None,
    }
    if tool.broken:
        found.update(file=f"tools/{tool.path.name}", line=tool.broken.line, reason=tool.broken.reason)
    return found


def find_tools(root: Path = ROOT) -> list[MyTool]:
    """Every tool in tools/, in the order of the names, also the broken ones. A file that starts with _ is no tool."""
    return [read_tool(path) for path in sorted((root / "tools").glob("*.py"))
            if path.is_file() and not path.name.startswith("_")]


def read_tool(path: Path) -> MyTool:
    tool = MyTool(path, title=path.stem)
    try:
        function = find_function(parse(path), path.stem)
        tool.title = read_title(function) or tool.title
        tool.purpose, labels = read_docstring(function)
        tool.values = read_values(function, labels)
    except Broken as broken:
        tool.broken = broken
    return tool


def parse(path: Path) -> ast.Module:
    """The syntax tree of the file. compile() also finds the errors that the tree does not show. Nothing runs."""
    try:
        data = path.read_bytes()
    except OSError as error:
        raise Broken(1, f"讀不到這個檔案：{error.strerror}") from error
    try:
        tree = ast.parse(data.decode("utf-8-sig"))
        compile(tree, path.name, "exec", dont_inherit=True)
        return tree
    except UnicodeDecodeError as error:
        raise Broken(data.count(b"\n", 0, error.start) + 1, "這個檔案不是 UTF-8 編碼。請用 UTF-8 重新存檔。") from error
    except SyntaxError as error:
        raise Broken(error.lineno, f"Python 語法錯誤：{in_chinese(error)}") from error
    except (ValueError, RecursionError, MemoryError) as error:
        raise Broken(1, f"Python 讀不懂這個檔案。Python 的訊息：{error}") from error


def in_chinese(error: SyntaxError) -> str:
    for pattern, text in SYNTAX_ERRORS:
        if re.search(pattern, error.msg):
            return text
    return f"這一行的寫法不對。Python 的訊息：{error.msg}"


# (pattern of the Python message, Chinese text)
SYNTAX_ERRORS = [
    (r"indent", "縮排不對。請檢查這一行前面的空格。"),
    (r"was never closed", "這一行的括號沒有關起來。"),
    (r"unmatched|does not match opening", "這一行的括號沒有成對。"),
    (r"unterminated", "這一行的引號沒有關起來。"),
    (r"expected ':'", "這一行少了冒號（:）。"),
]


def find_function(tree: ast.Module, name: str) -> ast.FunctionDef:
    if not re.fullmatch(r"[A-Za-z][A-Za-z0-9_]*", name):
        raise Broken(1, f"檔名 {name}.py 不能用。檔名要用英文，只能有英文字母、數字和底線，例如 add_note.py。")
    functions = [node for node in tree.body if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))]
    same_name = [node for node in functions if node.name == name]
    if not same_name:
        raise Broken(functions[0].lineno if functions else 1,
                     f"找不到名字是 {name} 的函式。函式的名字要和檔名相同：def {name}(...)。")
    function = same_name[-1]   # Python also uses the last one
    if isinstance(function, ast.AsyncFunctionDef):
        raise Broken(function.lineno, "工具不能用 async def。請改成 def。")
    return function


def read_title(function: ast.FunctionDef) -> str | None:
    """The Chinese name from @tool("登記點心"), or None when the function has no @tool."""
    for decorator in function.decorator_list:
        called = isinstance(decorator, ast.Call)
        name = decorator.func if called else decorator
        if getattr(name, "id", getattr(name, "attr", None)) != "tool":   # tool, or shell.tool
            continue
        if called and len(decorator.args) == 1 and not decorator.keywords:
            text = decorator.args[0]
            if isinstance(text, ast.Constant) and isinstance(text.value, str) and text.value.strip():
                return text.value.strip()
        raise Broken(decorator.lineno, "@tool 裡只能有一段用引號包起來的文字，例如 @tool(\"登記點心\")。"
                                       "不能用變數或 f-string，也不能空白。")
    return None


def parameters(function: ast.FunctionDef) -> list[tuple[ast.arg, bool]]:
    """Each parameter that a value can fill, with True when it has no default."""
    args = function.args
    with_default = len(args.defaults)
    required = [True] * (len(args.args) - with_default) + [False] * with_default
    return list(zip(args.args, required)) + [
        (arg, default is None) for arg, default in zip(args.kwonlyargs, args.kw_defaults)]


def read_values(function: ast.FunctionDef, labels: dict[str, str]) -> list[Value]:
    args = function.args
    for stars, arg in (("*", args.vararg), ("**", args.kwarg)):
        if arg:
            raise Broken(arg.lineno, f"工具不能用 {stars}{arg.arg}。請把每一個值分開寫。")
    if args.posonlyargs:
        raise Broken(args.posonlyargs[0].lineno, "工具的括號裡不能用 /。請刪掉它。")
    return [Value(arg.arg, labels.get(arg.arg, arg.arg), read_type(arg), required)
            for arg, required in parameters(function)]


def read_type(arg: ast.arg) -> str:
    if arg.annotation is None:
        return "text"
    written = ast.unparse(arg.annotation)
    if written not in TYPES:
        raise Broken(arg.lineno, f"值 {arg.arg} 的型別 {written} 不能用。"
                                 "只能用 str（文字）、int（整數）、float（小數）或 bool（是或否）。")
    return TYPES[written]


def read_docstring(function: ast.FunctionDef) -> tuple[str, dict[str, str]]:
    """(purpose, labels). A line `name: 名字` is the label of the value name. The purpose is the text before them."""
    names = {arg.arg for arg, _ in parameters(function)}
    purpose, labels = [], {}
    for line in (ast.get_docstring(function) or "").splitlines():
        label = re.match(r"\s*(\w+)\s*[:：]\s*(\S.*)", line)
        if label and label[1] in names:
            labels.setdefault(label[1], label[2].strip())
        elif not labels:
            purpose.append(line)
    return "\n".join(purpose).strip(), labels
