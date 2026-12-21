"""對照 on the 我的工具 page: where the text of the program has each thing that the agent sees (docs/adr/0009)."""

import re

import pytest
import requests

from shell import my_tools_page

ORDER_SNACK = '''\
from shell import tool


@tool("登記點心")
def order_snack(name: str, count: int = 1) -> str:
    """幫一位同學登記點心。

    name: 名字
    count: 幾份
    """
    return f"已登記：{name}"
'''


@pytest.fixture
def read(tmp_path):
    """read(program) gives the tool order_snack from the list of the page."""
    (tmp_path / "tools").mkdir()
    page = my_tools_page.start(tmp_path, 8790)

    def read_program(program: str) -> dict:
        (tmp_path / "tools" / "order_snack.py").write_bytes(program.encode())
        [tool] = requests.get(page.url + "api/tools", timeout=10).json()["tools"]
        return tool

    yield read_program
    page.stop()


def cut(tool: dict, place: dict | None) -> str | None:
    """The text at a place, as the browser cuts it: a string there counts UTF-16 units."""
    if place is None:
        return None
    lines = [line.encode("utf-16-le") for line in re.split(r"\r\n|\r|\n", tool["text"])]
    lines = lines[place["line"] - 1:place["end_line"]]
    lines[-1] = lines[-1][:place["end_column"] * 2]
    lines[0] = lines[0][place["column"] * 2:]
    return "\n".join(line.decode("utf-16-le") for line in lines)


def lit(tool: dict) -> dict:
    """The text of each place."""
    places = tool["places"]
    return {name: [cut(tool, place) for place in places[name]] for name in ("title", "tool_name", "purpose", "result")
            } | {"values": {name: (cut(tool, value["parameter"]), cut(tool, value["label"]))
                            for name, value in places["values"].items()}}


def test_each_thing_that_the_agent_sees_has_its_place(read):
    assert lit(read(ORDER_SNACK)) == {
        "title": ['"登記點心"'],
        "tool_name": ["order_snack"],
        "purpose": ["幫一位同學登記點心。"],
        "values": {"name": ("name: str", "name: 名字"), "count": ("count: int", "count: 幾份")},
        "result": ['return f"已登記：{name}"'],
    }


def test_a_place_has_the_line_from_1_and_the_column_from_0(read):
    assert read(ORDER_SNACK)["places"]["tool_name"] == [{"line": 5, "column": 4, "end_line": 5, "end_column": 15}]


def test_chinese_and_emoji_before_a_place_do_not_move_it(read):
    tool = read('''\
@tool("🍪登記👩‍🍳點心")
def order_snack(名字: str = "🍪🍪", count: int = 1):
    """🍪 幫同學👩‍🍳登記。

    名字: 🍪 誰要吃
    count：幾份🍪
    """
    點心 = "🍪"; return 點心 + "好了🍪"
''')
    assert lit(tool) == {
        "title": ['"🍪登記👩‍🍳點心"'],
        "tool_name": ["order_snack"],
        "purpose": ["🍪 幫同學👩‍🍳登記。"],
        "values": {"名字": ("名字: str", "名字: 🍪 誰要吃"), "count": ("count: int", "count：幾份🍪")},
        "result": ['return 點心 + "好了🍪"'],
    }
    assert tool["places"]["values"]["count"]["parameter"]["column"] == 34   # one 🍪 counts as two
    assert tool["places"]["result"][0]["column"] == 15


@pytest.mark.parametrize("line_end", ["\n", "\r\n", "\r"])
def test_parameters_on_more_lines(read, line_end):
    tool = read('''\
# \f \u2028 no new line for Python or for the page
@tool(
    "登記點心"
)
def order_snack(
    name: str,   # 名字
    *,
    count: int
        = 1,
):
    """登記。

    name: 名字
    """
    return (
        name
    )
'''.replace("\n", line_end))
    assert lit(tool) == {
        "title": ['"登記點心"'],
        "tool_name": ["order_snack"],
        "purpose": ["登記。"],
        "values": {"name": ("name: str", "name: 名字"), "count": ("count: int", None)},
        "result": ["return (\n        name\n    )"],
    }
    assert [tool["places"]["values"][name]["parameter"]["line"] for name in ("name", "count")] == [6, 8]


def test_the_chinese_name_is_at_the_function_name_when_there_is_no_tool_decorator(read):
    tool = read("def order_snack(name):\n    return name\n")
    assert lit(tool) == {"title": ["order_snack"], "tool_name": ["order_snack"], "purpose": [],
                         "values": {"name": ("name", None)}, "result": ["return name"]}


def test_a_function_with_no_docstring_and_no_return(read):
    assert lit(read('@tool("登記")\ndef order_snack():\n    pass\n')) == {
        "title": ['"登記"'], "tool_name": ["order_snack"], "purpose": [], "values": {}, "result": []}


def test_the_purpose_has_a_place_on_each_line_before_the_values(read):
    tool = read('''\
def order_snack(name):
    """'點心' 登記。

    一次一份。
    name: 名字
    做完會說一聲。
    """
''')
    assert lit(tool)["purpose"] == ["'點心' 登記。", "一次一份。"]


def test_the_whole_docstring_is_the_place_when_an_escape_hides_the_line(read):
    docstring = r'"""登記點心。\n\n    name: 名字\n    count: 幾\u4efd"""'
    tool = read(f"def order_snack(name, count):\n    {docstring}\n    return name\n")
    assert [value["label"] for value in tool["values"]] == ["名字", "幾份"]
    assert lit(tool)["purpose"] == ["登記點心。"]
    assert lit(tool)["values"] == {"name": ("name", docstring), "count": ("count", docstring)}


def test_the_purpose_is_the_whole_docstring_when_an_escape_changes_it(read):
    docstring = '"""登記\\t點心。\n    一次一份。\n    name: 名字"""'
    tool = read(f"def order_snack(name):\n    {docstring}\n")
    assert lit(tool)["purpose"] == [docstring]
    assert lit(tool)["values"] == {"name": ("name", "name: 名字")}


def test_each_return_of_the_function_has_a_place_but_not_one_of_a_function_inside(read):
    tool = read('''\
def order_snack(count: int):
    def price():
        return 10
    class Snack:
        def name(self):
            return "餅乾"
    if count < 1:
        return "沒有登記"
    try:
        for _ in range(count):
            with open("a") as file:
                return file.read()
    except OSError:
        return "讀不到"
    finally:
        price()
    match count:
        case 1:
            return "一份"
    return "好幾份"
''')
    assert lit(tool)["result"] == ['return "沒有登記"', "return file.read()", 'return "讀不到"', 'return "一份"',
                                   'return "好幾份"']
    assert [place["line"] for place in tool["places"]["result"]] == [8, 12, 14, 19, 20]


def test_a_broken_tool_has_no_places(read):
    tool = read("def order_snack(name: list):\n    return name\n")
    assert (tool["usable"], tool["places"]) == (False, None)


def test_the_places_come_from_the_text_and_nothing_runs(read, tmp_path):
    ran = tmp_path / "ran.txt"
    tool = read(f"open({str(ran)!r}, 'w').close()\ndef order_snack():\n    return 1\n")
    assert lit(tool)["result"] == ["return 1"]
    assert not ran.exists()
