"""The project of the student: can the update start, which version does it have, and the two commits."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

import app_opens
from repo import GitError, Stop, git, head, is_root, listed, names, text
from template import VERSION, Template, Version, read_version

FROM_LIST = ("--pathspec-from-file=-", "--pathspec-file-nul")
HALF_DONE = ("MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD", "rebase-merge", "rebase-apply", "BISECT_LOG")
EXAMPLES = (".example", ".sample", ".template")
ONLY_HERE = (".venv", ".vcstage")   # .vcstage has the secret code of 我的工具
NOT_IN_COPY = {".git", ".venv", ".vcstage", "__pycache__", "node_modules"}


def is_env(path: str) -> bool:
    """.env in any folder, and copies such as .env.bak. Not .env.example."""
    return any(part == ".env" or part.startswith(".env.") and not part.endswith(EXAMPLES)
               for part in path.casefold().split("/"))


def stays_out(path: str) -> bool:
    """These files never get into a commit, also when the student changed .gitignore."""
    return is_env(path) or any(part in ONLY_HERE for part in path.casefold().split("/"))


class Project:
    def __init__(self, folder: Path):
        self.folder = folder

    def check_place(self) -> None:
        if not self.folder.is_dir():
            raise Stop(f"找不到資料夾 {self.folder}，請確認專案的位置，再試一次。")
        if not (self.folder / "stage").is_dir() and not (self.folder / VERSION).is_file():
            raise Stop(f"{self.folder} 不是 VCStage 專案，請指定裡面有 stage 的專案資料夾，再試一次。")
        if not is_root(self.folder):
            git(self.folder, "--version")   # without git, this is the reason
            raise Stop("這個專案沒有自己的 git，所以沒有改任何檔案，請先同意 Coding Agent 在專案資料夾建立 git，再試一次。")

    def check_closed(self) -> None:
        """An open VCStage holds the lock of shell/tool_port.py. The system frees it, also after a crash."""
        try:
            lock = (self.folder / ".vcstage" / "tools.lock").open("r+b")
        except OSError:
            return   # it was never open here
        with lock:
            try:
                if os.name == "nt":
                    import msvcrt
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                    lock.seek(0)
                    msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except (PermissionError, BlockingIOError) as error:
                raise Stop("VCStage 還開著，請在執行 uv run app 的視窗按 Ctrl+C 關掉它，再試一次。") from error

    def check_git(self) -> None:
        """Can git take a commit now?"""
        if any((self.git_folder() / name).exists() for name in HALF_DONE) or git(self.folder, "ls-files", "-uz"):
            raise Stop("這個專案有一個合併（或類似的 git 動作）做到一半，請先讓 Coding Agent 把它做完或取消，再試一次。")
        if self.branch() is None:
            raise Stop("這個專案現在不在 git 的分支上，請先讓 Coding Agent 切回平常用的分支，再試一次。")
        try:
            for who in ("AUTHOR", "COMMITTER"):
                git(self.folder, "var", f"GIT_{who}_IDENT", settings=["user.useConfigOnly=true"])
        except GitError as error:
            raise Stop("git 還沒有設定你的名字和 Email，請先設定 git 的 user.name 和 user.email，再試一次。") from error
        kept = self._committed() & self._tracked()
        env = [path for path in sorted(kept) if ".env" in path.casefold().split("/")]
        if env:
            raise Stop(f"git 已經在記錄 {'、'.join(env)}，它不可以進 commit，"
                       "請先讓 Coding Agent 執行 git rm --cached 讓 git 不再記錄它（檔案會留著），再試一次。")

    def git_folder(self) -> Path:
        return Path(text(git(self.folder, "rev-parse", "--absolute-git-dir")).rstrip("\n"))

    def branch(self) -> str | None:
        try:
            return text(git(self.folder, "symbolic-ref", "--quiet", "HEAD")).strip()
        except GitError:
            return None

    def version(self, template: Template) -> Version:
        """From the version file, then from the git history, and then the first publication."""
        file = self.folder / VERSION
        if file.is_file():
            found = read_version(file.read_bytes())
            if found:
                return template.find(found["commit"])
        for at in self._history():
            try:
                found = read_version(git(self.folder, "show", f"{at}:{VERSION}"))
            except GitError:   # this commit deleted it
                continue
            if found:
                return template.find(found["commit"])
        if file.exists():   # the first publication has no version file, so it is not that one
            raise Stop(f"看不懂專案的版本檔 {VERSION}，所以沒有改任何檔案，請找老師幫忙。")
        return template.first()

    def _history(self) -> list[str]:
        if head(self.folder) is None:
            return []
        return text(git(self.folder, "log", "--full-history", "--format=%H", "--", VERSION)).split()

    def _committed(self) -> set[str]:
        return set(names(git(self.folder, "ls-tree", "-rz", "--name-only", "HEAD"))) if head(self.folder) else set()

    def _tracked(self) -> set[str]:
        return set(names(git(self.folder, "ls-files", "-z")))

    def commit_student_work(self, message: str, also: list[str]) -> list[str]:
        """Commit all that the student has now. also: files that must be in it, although .gitignore names them.
        Gives the files that stay out and that .gitignore does not name."""
        committed, tracked = self._committed(), self._tracked()
        staged = [path for path in tracked - committed if stays_out(path)]
        if staged:   # the file stays, only git forgets it
            git(self.folder, "update-index", "-z", "--force-remove", "--stdin", given=listed(staged))
        others = names(git(self.folder, "ls-files", "-z", "--others", "--exclude-standard"))
        # "folder/" is another git repo inside the project. It has its own commits
        new = {path for path in others if not path.endswith("/")} | (set(also) - tracked)
        git(self.folder, "add", "-u")
        wanted = sorted(path for path in new if not stays_out(path))
        if wanted:
            git(self.folder, "add", "-f", *FROM_LIST, given=listed(wanted))
        if any(stays_out(path) for path in self._tracked() - committed):
            raise Stop(".env 差一點進 commit，所以沒有改任何檔案，請找老師幫忙。")
        if head(self.folder) is None or names(git(self.folder, "diff", "--cached", "--name-only", "-z", "HEAD")):
            git(self.folder, "commit", "--quiet", "--allow-empty", "-F", "-", given=message.encode("utf-8"))
        return sorted(path for path in others if path.endswith("/") or is_env(path))

    def commit_only(self, paths: list[str], message: str) -> None:
        """Commit these files, and nothing else that changed."""
        known = self._tracked() | self._committed()
        there = [path for path in paths if path in known or (self.folder / path).exists()]
        tracked = self._tracked()
        git(self.folder, "add", "-f", "-A", *FROM_LIST,
            given=listed(path for path in there if path in tracked or (self.folder / path).exists()))
        words = tempfile.NamedTemporaryFile(prefix="vcstage-message-", delete=False)   # stdin has the paths
        try:
            with words:
                words.write(message.encode("utf-8"))
            git(self.folder, "commit", "--quiet", "--allow-empty", "--only", "-F", words.name, *FROM_LIST, given=listed(there))
        finally:
            os.unlink(words.name)

    def unstage(self, paths: list[str]) -> None:
        """git forgets what commit_only() prepared. The files do not change."""
        known = self._tracked() | self._committed()
        paths = [path for path in paths if path in known]
        if paths:
            git(self.folder, "reset", "--quiet", *FROM_LIST, given=listed(paths))

    def why_it_does_not_open(self) -> str | None:
        """Try a copy without .env: the app applies Migrations at the start, and the data of the student must not change."""
        with tempfile.TemporaryDirectory(prefix="vcstage-try-", ignore_cleanup_errors=True) as place:
            copy = Path(place) / "project"
            try:
                shutil.copytree(self.folder, copy, ignore=_not_in_copy, ignore_dangling_symlinks=True)
            except (shutil.Error, OSError) as error:
                return f"不能複製專案來試開：{error}"
            try:
                return app_opens.why_it_does_not_open(copy)
            except FileNotFoundError:
                return "這台電腦找不到 uv。"


def _not_in_copy(folder: str, inside: list[str]) -> set[str]:
    is_junction = getattr(os.path, "isjunction", lambda _path: False)   # new in Python 3.12
    return {name for name in inside
            if name.casefold() in NOT_IN_COPY or is_env(name) or is_junction(os.path.join(folder, name))
            or os.path.islink(os.path.join(folder, name)) and os.path.isdir(os.path.join(folder, name))}
