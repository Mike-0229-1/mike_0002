"""Change a tool on the 我的工具 page: the check of a text that is not saved, and the save (docs/adr/0009)."""

import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest
import requests
from test_my_tools_try import STAGE, TryProject
from test_my_tools_use import ORDER_SNACK, SNACK, wait_until

from shell import agent_list

NEW = ORDER_SNACK.replace("已登記：", "寫好了：")
BROKEN = ORDER_SNACK.replace("str:\n", "str\n")   # line 5 has no colon
OTHER_NAME = ORDER_SNACK.replace("def order_snack", "def order_cake")


class SaveProject(TryProject):
    @property
    def file(self):
        return self.root / "tools" / "order_snack.py"

    def ask(self, entry, origin=None, **body) -> requests.Response:
        origin = self.page.url.rstrip("/") if origin is None else origin
        return requests.post(self.page.url + f"api/tools/{entry}", json=body, timeout=40,
                             headers={"Origin": origin} if origin else {})

    def check_text(self, text, tool_name="order_snack") -> dict:
        response = self.ask("check", tool_name=tool_name, text=text)
        assert response.status_code == 200, response.text
        return response.json()

    def save(self, text, version=None, tool_name="order_snack") -> dict:
        """Save as the page does: with the version that the list gave when the student began."""
        response = self.ask("save", tool_name=tool_name, text=text, version=version or self.version)
        assert response.status_code == 200, response.text
        return response.json()

    @property
    def version(self) -> str:
        return self.listed("order_snack")["version"]

    @property
    def previous(self) -> dict | None:
        """The 上一版, as the file in .vcstage/ keeps it for the restore."""
        file = self.root / ".vcstage" / "previous" / "order_snack.json"
        return json.loads(file.read_text(encoding="utf-8")) if file.exists() else None

    def assert_not_saved(self, before: bytes) -> None:
        assert self.file.read_bytes() == before
        assert self.previous is None
        assert not list((self.root / ".vcstage").rglob("*.tmp"))


@pytest.fixture
def project(tmp_path):
    project = SaveProject(tmp_path)
    project.file.write_bytes(ORDER_SNACK.encode())   # with \n on each computer
    yield project
    project.stop()


# --- the check of a text that is not saved
def test_a_good_text_passes_the_check_and_nothing_runs_or_changes(project):
    before = project.file.read_bytes()
    text = "open('ran', 'w').close()\n" + NEW
    answer = project.check_text(text)
    assert (answer["ok"], answer["tool_name"], answer["title"]) == (True, "order_snack", "登記點心")
    assert answer["places"]["tool_name"] == [{"line": 6, "column": 4, "end_line": 6, "end_column": 15}]
    assert not (project.root / "ran").exists()
    assert project.file.read_bytes() == before


def test_the_check_has_the_line_and_the_reason(project):
    answer = project.check_text(BROKEN)
    assert (answer["ok"], answer["error"], answer["line"]) == (False, "tool_broken", 5)
    assert "冒號" in answer["reason"] and "第 5 行" in answer["message"]


def test_another_english_name_is_a_job_for_the_coding_agent(project):
    answer = project.check_text(OTHER_NAME)
    assert (answer["error"], answer["line"]) == ("tool_broken", 5)
    assert "Coding Agent" in answer["reason"]


def test_the_check_has_the_same_limit_as_the_save(project):
    assert project.check_text(filled(100_000))["ok"] is True
    assert project.check_text(filled(100_001))["error"] == "too_long"


def filled(size) -> str:
    """A good program of this many characters. The Chinese ones have three bytes."""
    return NEW + "#" + "字" * (size - len(NEW) - 1)


# --- a save
def test_the_next_try_and_the_agent_use_the_saved_program(project):
    answer = project.save(NEW)
    assert (answer["ok"], answer["tool_name"], answer["title"]) == (True, "order_snack", "登記點心")
    assert answer["tool"] == project.listed("order_snack")
    assert answer["tool"]["text"] == NEW
    assert project.try_out("order_snack", SNACK)["result"] == "寫好了：小明，雞蛋糕"
    assert project.use("order_snack", SNACK)["result"] == "寫好了：小明，雞蛋糕"


def test_a_second_save_starts_from_the_version_of_the_first(project):
    version = project.save(NEW)["tool"]["version"]
    assert project.save(NEW + "# 1\n", version)["ok"] is True
    assert project.save(NEW + "# 2\n", version)["error"] == "file_changed"


@pytest.mark.parametrize("text", [BROKEN, OTHER_NAME], ids=["syntax", "another name"])
def test_a_text_that_does_not_pass_the_check_is_not_saved(project, text):
    before = project.file.read_bytes()
    answer = project.save(text)
    assert (answer["ok"], answer["error"], answer["line"]) == (False, "tool_broken", 5)
    project.assert_not_saved(before)
    assert project.use("order_snack", SNACK)["ok"] is True


def test_a_save_does_not_overwrite_the_change_of_another_program(project):
    version = project.version
    other = ORDER_SNACK.replace("一份點心", "很多點心").encode()
    project.file.write_bytes(other)
    answer = project.save(NEW, version)
    assert answer["error"] == "file_changed" and "Coding Agent" in answer["message"]
    project.assert_not_saved(other)


def test_the_limit_of_a_program_is_100_000_characters(project):
    before = project.file.read_bytes()
    answer = project.save(filled(100_001))
    assert answer["error"] == "too_long" and "100,000" in answer["message"]
    project.assert_not_saved(before)
    assert project.save(filled(100_000))["ok"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to replace an open file")
def test_a_locked_file_is_not_saved_and_the_previous_version_stays(project):
    project.save(NEW)
    saved, previous = project.file.read_bytes(), project.previous
    with project.file.open("rb"):
        answer = project.save(NEW + "# 2\n")
    assert answer["error"] == "file_locked" and "沒有存檔" in answer["message"]
    assert (project.file.read_bytes(), project.previous) == (saved, previous)
    assert project.save(NEW + "# 2\n")["ok"] is True


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to replace an open file")
def test_a_program_that_has_the_file_during_the_save_does_not_lose_its_change(project, monkeypatch):
    monkeypatch.setattr(agent_list, "RETRY_SECONDS", (0.1,) * 100)   # the save waits until the other program is ready
    other = ORDER_SNACK.replace("一份點心", "很多點心").encode()
    version = project.version
    with ThreadPoolExecutor(1) as pool, project.file.open("r+b") as file:
        saving = pool.submit(project.save, NEW, version)
        wait_until((project.root / ".vcstage" / "previous" / "order_snack.py.tmp").exists)
        file.write(other)
    assert saving.result()["error"] == "file_changed"
    project.assert_not_saved(other)


# --- the bytes of the file
@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"], ids=["no BOM", "BOM"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_the_newlines_and_the_bom_stay(project, newline, bom):
    project.file.write_bytes(bom + ORDER_SNACK.replace("\n", newline).encode())
    assert project.save(NEW + "# 新的一行\n")["ok"] is True   # a text box in a browser has only \n
    assert project.file.read_bytes() == bom + (NEW + "# 新的一行\n").replace("\n", newline).encode()


def test_a_file_with_two_kinds_of_newlines_keeps_them_in_the_lines_that_did_not_change(project):
    project.file.write_bytes(b"A = 1\r\nB = 2\n" + ORDER_SNACK.encode() + b"C = 3\r\nD = 4\n")
    assert project.save("A = 1\nB = 2\n" + NEW + "C = 3\nD = 4\n")["ok"] is True
    assert project.file.read_bytes() == b"A = 1\r\nB = 2\n" + NEW.encode() + b"C = 3\r\nD = 4\n"


# --- only a tool in the list
@pytest.mark.parametrize("name", ["_prices", "../tools/order_snack", "tools/order_snack", "order_snack.py", "new", ""])
@pytest.mark.parametrize("entry", ["check", "save"])
def test_only_the_name_of_a_tool_in_the_list_is_good(project, entry, name):
    project.write(_prices="A = 1\n")
    before = {path.name: path.read_bytes() for path in (project.root / "tools").glob("*.py")}
    answer = project.ask(entry, tool_name=name, text=NEW, version=project.version).json()
    assert answer["error"] == "tool_not_found"
    assert {path.name: path.read_bytes() for path in (project.root / "tools").glob("*.py")} == before


@pytest.mark.parametrize("body", [{}, {"tool_name": 3, "text": NEW, "version": "x"},
                                  {"tool_name": "order_snack", "version": "x"},
                                  {"tool_name": "order_snack", "text": NEW}])
def test_a_body_that_is_not_a_save_changes_nothing(project, body):
    before = project.file.read_bytes()
    assert project.ask("save", **body).json()["error"] == "invalid_request"
    project.assert_not_saved(before)


def test_a_broken_tool_can_be_repaired(project):
    project.file.write_bytes(BROKEN.encode())
    answer = project.save(ORDER_SNACK)
    assert (answer["ok"], answer["tool"]["usable"]) == (True, True)
    assert project.use("order_snack", SNACK)["ok"] is True


def test_a_file_that_is_not_utf_8_is_not_saved(project):
    before = ORDER_SNACK.encode("big5")
    project.file.write_bytes(before)
    answer = project.save(NEW)
    assert answer["error"] == "not_utf8" and "UTF-8" in answer["message"]
    project.assert_not_saved(before)


# --- who can check and save
@pytest.mark.parametrize("origin", [STAGE, "https://example.com", "null", ""])
@pytest.mark.parametrize("entry", ["check", "save"])
def test_the_stage_and_other_sites_cannot_check_or_save(project, entry, origin):
    before = project.file.read_bytes()
    assert project.ask(entry, origin, tool_name="order_snack", text=NEW, version=project.version).status_code == 403
    project.assert_not_saved(before)


# --- the 上一版 for the restore
def test_a_save_keeps_the_old_program_and_the_version_that_it_wrote(project):
    old = b"\xef\xbb\xbf" + ORDER_SNACK.replace("\n", "\r\n").encode()
    project.file.write_bytes(old)
    project.save(NEW)
    assert project.previous["text"].encode() == old   # with its newlines and its BOM
    assert project.previous["saved_version"] == project.version == hashlib.sha256(project.file.read_bytes()).hexdigest()
    project.file.write_bytes(ORDER_SNACK.encode())   # the Coding Agent
    assert project.previous["saved_version"] != project.version


def test_only_the_last_program_stays(project):
    project.save(NEW)
    project.save(NEW + "# 2\n")
    assert project.previous["text"] == NEW


def test_a_save_without_a_change_keeps_the_previous_version(project):
    project.save(NEW)
    before = project.previous
    assert project.save(NEW)["ok"] is True
    assert project.previous == before


def test_a_broken_old_program_does_not_become_the_previous_version(project):
    project.file.write_bytes(BROKEN.encode())
    project.save(ORDER_SNACK)
    assert project.previous is None
    project.save(NEW)
    project.file.write_bytes(BROKEN.encode())
    project.save(NEW + "# 2\n")
    assert project.previous == {"text": ORDER_SNACK, "saved_version": project.version}   # the one before it
