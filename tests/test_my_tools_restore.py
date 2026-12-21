"""還原上一版 on the 我的工具 page: the swap of the saved program and the one before it (docs/adr/0009)."""

import json
import os
import sys

import pytest
from test_my_tools_save import BROKEN, NEW, SaveProject
from test_my_tools_try import STAGE, STAGE_PORT
from test_my_tools_use import ORDER_SNACK, SNACK

from shell import my_tools_page

OLD = ORDER_SNACK
CHANGED_LATER = "這個檔案後來被改過。要改回去，請告訴 Coding Agent。"


class RestoreProject(SaveProject):
    def restore(self, version=None) -> dict:
        """Restore as the page does: with the version of the program on the screen."""
        response = self.ask("restore", tool_name="order_snack", version=version or self.version)
        assert response.status_code == 200, response.text
        return response.json()

    @property
    def no_restore(self) -> str | None:
        """Why the button is off, or None when the student can restore."""
        return self.listed("order_snack")["no_restore"]

    def start_again(self) -> None:
        self.page.stop()
        self.page = my_tools_page.start(self.root, STAGE_PORT)

    def write_note(self, **note) -> None:
        folder = self.root / ".vcstage" / "previous"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "order_snack.json").write_text(json.dumps(note), encoding="utf-8")

    def files(self) -> dict:
        """Each file that a save or a restore can change, with its bytes."""
        folders = (self.root / "tools", self.root / ".vcstage" / "previous")
        return {path: path.read_bytes() for folder in folders for path in folder.glob("*") if path.is_file()}


@pytest.fixture
def project(tmp_path):
    project = RestoreProject(tmp_path)
    project.file.write_bytes(OLD.encode())   # with \n on each computer
    yield project
    project.stop()


# --- the swap
def test_a_restore_brings_the_old_program_back_and_a_second_one_the_new_program(project):
    project.save(NEW)
    assert project.no_restore is None
    answer = project.restore()
    assert (answer["ok"], answer["tool_name"], answer["title"]) == (True, "order_snack", "登記點心")
    assert answer["tool"] == project.listed("order_snack")
    assert project.file.read_bytes() == OLD.encode()
    assert project.restore()["ok"] is True
    assert project.file.read_bytes() == NEW.encode()
    assert project.no_restore is None


def test_the_next_try_and_the_agent_use_the_restored_program(project):
    project.save(NEW)
    project.restore()
    assert project.try_out("order_snack", SNACK)["result"] == "已登記：小明，雞蛋糕"
    assert project.use("order_snack", SNACK)["result"] == "已登記：小明，雞蛋糕"


@pytest.mark.parametrize("bom", [b"", b"\xef\xbb\xbf"], ids=["no BOM", "BOM"])
@pytest.mark.parametrize("newline", ["\n", "\r\n"], ids=["LF", "CRLF"])
def test_the_newlines_and_the_bom_stay_in_both_programs(project, newline, bom):
    old, new = (bom + text.replace("\n", newline).encode() for text in (OLD, NEW))
    project.file.write_bytes(old)
    project.save(NEW)
    project.restore()
    assert project.file.read_bytes() == old
    project.restore()
    assert project.file.read_bytes() == new


def test_the_previous_version_is_there_after_a_restart(project):
    project.save(NEW)
    project.start_again()
    project.restore()
    project.start_again()
    project.restore()
    assert project.file.read_bytes() == NEW.encode()


def test_only_one_previous_version_stays(project):
    project.save(NEW)
    project.save(NEW + "# 2\n")
    project.restore()
    assert project.file.read_bytes() == NEW.encode()
    assert project.previous == {"text": NEW + "# 2\n", "saved_version": project.version}
    assert [path.name for path in (project.root / ".vcstage" / "previous").iterdir()] == ["order_snack.json"]


# --- no restore
def test_without_a_save_there_is_no_restore(project):
    before = project.files()
    assert "上一版" in project.no_restore
    assert project.restore()["error"] == "no_previous"
    assert project.files() == before


@pytest.mark.parametrize("program", [OLD.replace("一份點心", "很多點心"), BROKEN], ids=["good", "broken"])
def test_a_restore_does_not_throw_away_the_change_of_another_program(project, program):
    seen = project.save(NEW)["tool"]["version"]
    project.file.write_bytes(program.encode())
    before = project.files()
    assert project.no_restore == CHANGED_LATER
    for version in (seen, project.version):   # the page can know the change already, or not yet
        answer = project.restore(version)
        assert (answer["error"], answer["message"]) == ("no_previous", CHANGED_LATER)
    assert project.files() == before


def test_a_second_click_on_the_same_program_does_not_swap_again(project):
    seen = project.save(NEW)["tool"]["version"]
    project.restore(seen)
    before = project.files()
    assert project.restore(seen)["error"] == "file_changed"
    assert project.files() == before


def test_a_note_that_nobody_can_read_is_no_previous_version(project):
    project.save(NEW)
    (project.root / ".vcstage" / "previous" / "order_snack.json").write_bytes(b'{"text": ')
    before = project.files()
    assert project.restore()["error"] == "no_previous"
    assert project.files() == before


@pytest.mark.skipif(sys.platform != "win32", reason="only Windows refuses to replace an open file")
def test_a_locked_file_is_not_restored_and_both_programs_stay(project):
    project.save(NEW)
    before = project.files()
    with project.file.open("rb"):
        answer = project.restore()
    assert answer["error"] == "file_locked" and "沒有還原" in answer["message"]
    assert project.files() == before
    assert project.restore()["ok"] is True


# --- a broken program is no 上一版
def test_after_a_repair_the_restore_goes_back_to_the_good_program_before_it(project):
    project.save(NEW)
    project.file.write_bytes(BROKEN.encode())   # the Coding Agent
    project.save(NEW + "# 2\n")
    project.restore()
    assert project.file.read_bytes() == OLD.encode()
    project.restore()
    assert project.file.read_bytes() == (NEW + "# 2\n").encode()


def test_after_a_repair_with_no_good_program_before_it_there_is_no_restore(project):
    project.file.write_bytes(BROKEN.encode())
    project.save(NEW)
    assert "上一版" in project.no_restore
    assert project.restore()["error"] == "no_previous"
    assert project.file.read_bytes() == NEW.encode()


def test_a_broken_previous_version_does_not_replace_a_good_program(project):
    project.save(NEW)
    project.write_note(text=BROKEN, saved_version=project.version)   # it was good for an older Python
    assert "上一版" in project.no_restore
    assert project.restore()["error"] == "no_previous"
    assert project.file.read_bytes() == NEW.encode()


def test_a_broken_program_goes_away_and_does_not_become_the_previous_version(project):
    project.file.write_bytes(BROKEN.encode())
    project.write_note(text=OLD, saved_version=project.version)   # it was good for an older Python
    assert project.no_restore is None
    assert project.restore()["tool"]["usable"] is True
    assert project.file.read_bytes() == OLD.encode()
    assert "上一版" in project.no_restore


# --- a stop in the middle
@pytest.mark.parametrize("swapped", [False, True], ids=["before the swap", "after the swap"])
@pytest.mark.parametrize("action", ["save", "restore"])
def test_a_crash_at_the_swap_loses_no_program(project, monkeypatch, action, swapped):
    project.save(NEW)
    replace = os.replace

    def crash(source, target):
        if swapped or target != project.file:
            replace(source, target)
        if target == project.file:
            raise RuntimeError("VCStage stops here")   # nothing of the save or the restore cleans up after it

    version = project.version
    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", crash)
        body = {"text": NEW + "# 2\n"} if action == "save" else {}
        assert project.ask(action, tool_name="order_snack", version=version, **body).status_code == 500
    project.start_again()
    before, after = (NEW, OLD) if action == "restore" else (NEW, NEW + "# 2\n")
    now, other = (after, before) if swapped else (before, OLD)
    assert project.file.read_bytes() == now.encode()
    assert project.restore()["ok"] is True
    assert project.file.read_bytes() == other.encode()
    project.restore()
    assert project.file.read_bytes() == now.encode()


def test_a_note_that_cannot_be_written_after_the_swap_does_not_undo_it(project, monkeypatch):
    project.save(NEW)
    replace, swapped = os.replace, []

    def fail(source, target):
        if swapped:
            raise OSError("the disk is full")
        replace(source, target)
        if target == project.file:
            swapped.append(target)

    with monkeypatch.context() as patch:
        patch.setattr(os, "replace", fail)
        answer = project.restore()
    assert (answer["ok"], answer["tool"]["no_restore"]) == (True, None)
    assert project.file.read_bytes() == OLD.encode()
    project.restore()
    assert project.file.read_bytes() == NEW.encode()


# --- only a tool in the list, and only from the page
@pytest.mark.parametrize("name", ["_prices", "../tools/order_snack", "order_snack.py", "new", ""])
def test_only_the_name_of_a_tool_in_the_list_is_good(project, name):
    project.save(NEW)
    project.write(_prices="A = 1\n")
    before = project.files()
    answer = project.ask("restore", tool_name=name, version=project.version).json()
    assert answer["error"] == "tool_not_found"
    assert project.files() == before


@pytest.mark.parametrize("body", [{}, {"tool_name": "order_snack"}, {"tool_name": 3, "version": "x"}])
def test_a_body_that_is_not_a_restore_changes_nothing(project, body):
    project.save(NEW)
    before = project.files()
    assert project.ask("restore", **body).json()["error"] == "invalid_request"
    assert project.files() == before


@pytest.mark.parametrize("origin", [STAGE, "https://example.com", "null", ""])
def test_the_stage_and_other_sites_cannot_restore(project, origin):
    project.save(NEW)
    before = project.files()
    assert project.ask("restore", origin, tool_name="order_snack", version=project.version).status_code == 403
    assert project.files() == before
