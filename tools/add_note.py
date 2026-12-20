from shell import db, tool


@tool("新增筆記")
def add_note(text: str) -> str:
    """在 notes 資料表新增一則筆記。

    text: 筆記內容
    """
    db.run("INSERT INTO notes (text) VALUES (?)", [text])
    return f"已新增筆記：{text}"
