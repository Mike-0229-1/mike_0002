"""The commands of 更新 VCStage. The Coding Agent runs them in this order: check, start, finish. cancel goes back."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from progress import CHANGING, COMMITTING, STARTED, Progress, remove, remove_empty, write
from project import Project
from repo import Stop
from template import BOTH, CHANGES, DELETED, KEPT, NEW, REPLACED, VERSION, File, Template, Version, compare

TITLES = {REPLACED: "換成新版", NEW: "新增", DELETED: "刪除", KEPT: "只有你改過，所以留著",
          BOTH: "你和新版都改過"}
HALF_WAY = "上一次更新停在一半，請先執行 cancel 退回更新前，再重新開始。"


def ready(project: Project) -> Progress:
    """The stops that each command has."""
    project.check_place()
    project.check_closed()
    project.check_git()
    return Progress(project)


def look(project: Project, template: Template) -> tuple[Version, Version, list[File]]:
    """The version of the project, the newest one, and the files."""
    if project.folder == template.folder:
        raise Stop("這是專案自己的更新程式，請把最新的 vcstage-template clone 到專案外面的暫存資料夾，再從那裡執行。")
    template.check_ready()
    old, new = project.version(template), template.newest()
    return old, new, [] if old.at == new.at else compare(template, old, new, project.folder)


def report(files: list[File]) -> dict[str, list[str]]:
    return {what: [file.path for file in files if file.what == what] for what in TITLES}


def show(found: dict[str, list[str]]) -> None:
    for what, title in TITLES.items():
        if found.get(what):
            print(f"\n{title}（{len(found[what])} 個）：")
            print("\n".join(f"  {path}" for path in found[what]))


def check(project: Project, template: Template) -> None:
    """List what an update does. No file changes."""
    progress = ready(project)
    if progress.is_open():
        raise Stop("上一次更新已經開始，還沒有完成，請執行 finish 完成它，或執行 cancel 退回更新前。"
                   if progress.data["phase"] == STARTED else HALF_WAY)
    old, new, files = look(project, template)
    print(f"現在的版本：{old}\n最新的版本：{new}")
    if old.at == new.at:
        print("已經是最新版，不用更新。")
        return
    show(report(files))
    if any(file.what == BOTH for file in files):
        print("\n有你和新版都改過的檔案，現在還不能更新。沒有改任何檔案。")
    else:
        print("\n可以更新。沒有改任何檔案。下一步執行 start。")


def start(project: Project, template: Template) -> None:
    """Commit the work of the student, and then change the files."""
    progress = ready(project)
    if progress.is_open():
        raise Stop("更新已經開始了，請執行 finish 完成它，或執行 cancel 退回更新前。"
                   if progress.data["phase"] == STARTED else HALF_WAY)
    old, new, files = look(project, template)
    if old.at == new.at:
        print(f"已經是最新版，不用更新：{new}")
        return
    found = report(files)
    if found[BOTH]:
        raise Stop(f"這些檔案你和新版都改過：{'、'.join(found[BOTH])}，所以沒有改任何檔案，請先找老師幫忙。")
    changes = [file for file in files if file.what in CHANGES]
    left_out = project.commit_student_work("更新 VCStage 以前，先保存現在的樣子",
                                           [file.path for file in changes if file.ours is not None])
    print("已經保存你現在的東西。")
    if left_out:
        print(f"這些沒有放進 commit：{'、'.join(left_out)}")
    try:
        progress.begin(changes, found, new)
        for file in changes:
            put(project.folder, file)
        progress.move_to(STARTED)
    except BaseException as error:
        if progress.data:
            progress.undo()
        if isinstance(error, OSError):
            raise Stop("有檔案不能換成新版，所以已經全部退回，請關掉正在用專案的程式，再試一次。", str(error)) from error
        raise
    show(found)
    print("\n檔案已經換好。下一步執行 finish。")


def put(folder: Path, file: File) -> None:
    place = folder / file.path
    if file.new is None:
        remove(place)
        for parent in place.parents:
            if folder in parent.parents:
                remove_empty(parent)
        return
    write(place, file.new)
    if file.is_program:
        place.chmod(place.stat().st_mode | 0o111)


def finish(project: Project, template: Template) -> None:
    """Commit the update when VCStage opens. If not, all files of the update go back."""
    progress = ready(project)
    was_open = progress.data is not None
    if not progress.is_open():
        if was_open:   # the program stopped directly after the commit
            print("更新已經完成了。")
            return
        raise Stop("還沒有開始更新，請先執行 check，再執行 start。")
    if progress.data["phase"] != STARTED:
        raise Stop(HALF_WAY)
    if progress.data["branch"] != project.branch():
        raise Stop("開始更新以後換過 git 的分支，請先切回原來的分支，再試一次。")
    found, version, paths = progress.data["report"], progress.data["version"], progress.paths()
    print("正在確認 VCStage 打得開，可能要幾分鐘。", flush=True)
    try:
        problem = project.why_it_does_not_open()
        if problem:
            raise Stop("更新後 VCStage 打不開，所以這次更新的檔案已經全部退回，請讓 Coding Agent 看下面的原因。", problem)
        progress.move_to(COMMITTING)
        write(project.folder / VERSION, progress.version_file())
        project.commit_only(paths, f"更新 VCStage 到 {version}")
    except BaseException as error:
        if progress.is_open():
            progress.undo()
        if isinstance(error, OSError):
            raise Stop("更新沒有完成，所以已經全部退回，請關掉正在用專案的程式，再試一次。", str(error)) from error
        raise
    progress.close()
    print(f"更新完成，現在的版本：{version}")
    show(found)
    print("\n已經 commit 在這台電腦，還沒有 push。")


def cancel(project: Project, template: Template) -> None:
    """Go back to the state before start. It also works after a program that stopped halfway."""
    project.check_place()
    project.check_closed()
    progress = Progress(project)
    if not progress.is_open():
        raise Stop("沒有正在做的更新，不用退回。")
    if progress.data["branch"] != project.branch():
        raise Stop("開始更新以後換過 git 的分支，請先切回原來的分支，再試一次。")
    progress.undo()
    print("已經退回更新前的樣子。")


COMMANDS = {"check": (check, "列出這次更新會改什麼，不改檔案"),
            "start": (start, "先 commit 學生現在的東西，再換檔案"),
            "finish": (finish, "確認 VCStage 打得開，再 commit。打不開就全部退回"),
            "cancel": (cancel, "放棄這次更新，全部退回更新前")}


def main() -> int:
    for stream in (sys.stdout, sys.stderr):   # a pipe on Windows is not UTF-8 by default
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    parser = argparse.ArgumentParser(prog="update_vcstage", description="更新 VCStage：把專案的範本檔案換成最新版")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, (_run, words) in COMMANDS.items():
        commands.add_parser(name, help=words, description=words).add_argument("project", help="專案的資料夾")
    given = parser.parse_args()
    template = Template(Path(__file__).resolve().parents[2])
    try:
        COMMANDS[given.command][0](Project(Path(given.project).resolve()), template)
    except Stop as stop:
        print(f"{stop}\n\n{stop.detail}" if stop.detail else stop, file=sys.stderr)
        return 1
    except OSError as error:
        print(f"讀寫檔案沒有成功，請關掉正在用專案的程式，再試一次。\n\n{error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
