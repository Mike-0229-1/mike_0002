"""One update that is not complete: what it changed, and the bytes of each file before it.

It is in the git folder of the project, so it never gets into a commit. The old bytes are there before the first file
changes. So undo() also works when the program stopped halfway."""

from __future__ import annotations

import json
import os
import shutil
from pathlib import Path

from repo import GitError, Stop, git, head
from project import Project
from template import VERSION, File, Version, same

FOLDER = "vcstage-update"
CHANGING, STARTED, COMMITTING = "changing", "started", "committing"


class Progress:
    def __init__(self, project: Project):
        self.project = project
        self.folder = project.git_folder() / FOLDER
        self.note = self.folder / "update.json"
        self.data = json.loads(self.note.read_text(encoding="utf-8")) if self.note.is_file() else None

    def is_open(self) -> bool:
        """False also when the commit was there and only the note was left. Then the note goes away."""
        if self.data and self.data["phase"] == COMMITTING and self._is_committed():
            self.close()
        return self.data is not None

    def _is_committed(self) -> bool:
        if head(self.project.folder) == self.data["head"]:
            return False
        try:
            return same(git(self.project.folder, "show", f"HEAD:{VERSION}"), self.version_file())
        except GitError:
            return False

    def version_file(self) -> bytes:
        return (self.folder / "version").read_bytes()

    def begin(self, files: list[File], report: dict[str, list[str]], new: Version) -> None:
        """Keep the bytes of these files and of the version file. Nothing in the project changes yet."""
        shutil.rmtree(self.folder, ignore_errors=True)   # from a program that stopped before it changed a file
        self.folder.mkdir(exist_ok=True)
        (self.folder / "version").write_bytes(new.content)
        kept = []
        for number, path in enumerate([*(file.path for file in files), VERSION]):
            place = self.project.folder / path
            exists = place.is_file()
            if exists:
                (self.folder / f"before-{number}").write_bytes(place.read_bytes())
            missing = [parent.relative_to(self.project.folder).as_posix() for parent in place.parents
                       if self.project.folder in parent.parents and not parent.exists()]
            kept.append({"path": path, "existed": exists, "mode": place.stat().st_mode if exists else None,
                         "new_folders": missing})
        self.data = {"phase": CHANGING, "branch": self.project.branch(), "head": head(self.project.folder),
                     "version": str(new), "files": kept, "report": report}
        self._write()

    def move_to(self, phase: str) -> None:
        self.data["phase"] = phase
        self._write()

    def _write(self) -> None:
        new = self.note.with_suffix(".new")
        with new.open("w", encoding="utf-8") as file:
            json.dump(self.data, file, ensure_ascii=False, indent=1)
            file.flush()
            os.fsync(file.fileno())
        os.replace(new, self.note)

    def paths(self) -> list[str]:
        return [file["path"] for file in self.data["files"]]

    def undo(self) -> None:
        """Each file of this update gets the bytes from before it. No other file changes."""
        failed = []
        for number, file in enumerate(self.data["files"]):
            place = self.project.folder / file["path"]
            try:
                if file["existed"]:
                    before = (self.folder / f"before-{number}").read_bytes()
                    if not place.is_file() or place.read_bytes() != before:
                        write(place, before)
                        os.chmod(place, file["mode"])
                else:
                    remove(place)
                    for folder in file["new_folders"]:   # the inner one first
                        remove_empty(self.project.folder / folder)
            except OSError:
                failed.append(file["path"])
        if failed:
            raise Stop(f"這些檔案還沒有退回：{'、'.join(failed)}，請關掉正在用它們的程式，再執行 cancel。")
        try:
            self.project.unstage(self.paths())
        except GitError:
            pass   # the files are back. The next commit of the student takes the files, not this
        self.close()

    def close(self) -> None:
        self.note.unlink(missing_ok=True)   # first: without the note there is no update
        shutil.rmtree(self.folder, ignore_errors=True)
        self.data = None


def write(place: Path, content: bytes) -> None:
    place.parent.mkdir(parents=True, exist_ok=True)
    place.write_bytes(content)


def remove(place: Path) -> None:
    place.unlink(missing_ok=True)


def remove_empty(folder: Path) -> None:
    try:
        folder.rmdir()
    except OSError:
        pass   # the student has something in it
