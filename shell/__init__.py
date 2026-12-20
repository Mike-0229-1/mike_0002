"""殼層（shell，後端）。學生可以自由客製；改完重新執行 uv run app 才會生效。"""


def tool(title: str):
    """@tool("登記點心") gives one of the 我的工具 its Chinese name. It does not change the function (docs/adr/0006).

    shell/my_tools.py reads the name from the text of the file, so it must be one text in quotes.
    """
    return lambda function: function
