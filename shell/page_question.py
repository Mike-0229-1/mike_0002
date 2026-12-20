"""網頁提問：學生的網頁用 agent.ask 問一個 Remote Agent（docs/adr/0008、docs/design/page-question.md）。

這裡只有提問的流程。HTTP 入口在 server.py，和平台的連線在 mitac.py。
"""

from __future__ import annotations

import threading
import uuid

from .mitac import AuthError, ForbiddenError, MitacError, NetworkError, NotFoundError, TooManyError

PAGE_PREFIX = "page-"   # 臨時 Session 的 ID 開頭。對話清單濾掉這些 Session
SESSION_NAME = "網頁提問"
CONFIRMATION_TOOL = "adk_request_confirmation"   # 平台的「需人工確認」：agent 停下來等人回答

# code: (HTTP 狀態, 給學生看的說明)。說明是 None 時，丟出錯誤的地方自己給說明。
ERRORS = {
    "empty_question": (400, "問題是空白的。"),
    "busy": (409, "上一個問題還在想，請等一下。"),
    "not_logged_in": (401, "尚未登入，請打開右邊的「Agent 設定」登入。"),
    "no_list": (400, "還沒有選 agent，請打開「Agent 設定」完成第 2 步。"),
    "list_broken": (400, None),
    # 這兩個的說明給沒有名單的舊專案，它的 App 沒有名字。有名單時，server.py 換成有名字的說明。
    "agent_not_found": (404, "找不到現在的 App，請到「Agent 設定」重新選一個。"),
    "agent_no_access": (403, "你的帳號不能用現在的 App，請到「Agent 設定」換成自己的 App。"),
    "agent_no_app": (400, None),
    "too_many": (429, "現在很多人在用，請過一下再試。"),
    "needs_confirmation": (502, "agent 要先得到確認才能繼續，網頁做不到。請換一個 agent，或問老師。"),
    "empty_answer": (502, "agent 沒有回覆文字。"),
    "network": (502, None),
    "agent_error": (502, None),
}


class PageQuestionError(Exception):
    """網頁提問沒有回答。message 是給學生看的中文說明，code 給程式判斷。"""

    def __init__(self, code: str, message: str | None = None):
        self.code = code
        self.status, text = ERRORS[code]
        self.message = message or text
        super().__init__(self.message)


IN_PROGRESS = threading.Lock()   # 一次只有一個網頁提問。右邊的聊天不算


def ask(client, space: int, app_id: int, question: str) -> str:
    """問一次，回傳回答的文字。已經有一個提問時，馬上丟 busy。不會自動重試，因為工具可能會重做。"""
    if not IN_PROGRESS.acquire(blocking=False):
        raise PageQuestionError("busy")
    try:
        return PageQuestion(client, space, app_id, question).run()
    finally:
        IN_PROGRESS.release()


class PageQuestion:
    """一次網頁提問，用自己的 Session。run() 在一個 thread 裡跑到結束，最後在背景刪掉 Session。"""

    def __init__(self, client, space: int, app_id: int, question: str):
        self._client, self._space, self._app_id, self._question = client, space, app_id, question
        self._session_id: str | None = None
        self._sent = False   # 問題可能已經送到平台

    def run(self) -> str:
        try:
            self._session_id = self._client.create_session(
                self._space, self._app_id, SESSION_NAME, session_id=PAGE_PREFIX + uuid.uuid4().hex[:12])
            return self._answer()
        except AuthError as e:
            raise PageQuestionError("not_logged_in") from e
        except TooManyError as e:
            wait = f"現在很多人在用，請過 {e.seconds} 秒再試。" if e.seconds else None
            raise PageQuestionError("too_many", wait) from e
        except ForbiddenError as e:
            raise PageQuestionError("agent_no_access") from e
        except NotFoundError as e:   # App 已經被刪掉
            raise PageQuestionError("agent_not_found") from e
        except NetworkError as e:
            raise PageQuestionError("network", self._explain(e)) from e
        except MitacError as e:
            raise PageQuestionError("agent_error", self._explain(e)) from e
        finally:
            if self._session_id is not None:   # 學生不用等刪除
                threading.Thread(target=self._delete_session, daemon=True).start()

    def _answer(self) -> str:
        stream = self._client.run_sse(self._space, self._app_id, self._session_id, self._question)
        self._sent = True
        texts = []
        try:
            for item in stream:
                if item.get("tool") == CONFIRMATION_TOOL:
                    raise PageQuestionError("needs_confirmation")
                texts.append(item.get("delta", ""))
        finally:
            stream.close()
        answer = "".join(texts)
        if not answer.strip():
            raise PageQuestionError("empty_answer")
        return answer

    def _explain(self, error: MitacError) -> str:
        return f"{str(error).removesuffix('。')}。它可能已經做了一部分。" if self._sent else str(error)

    def _delete_session(self) -> None:
        try:
            self._client.delete_session(self._space, self._app_id, self._session_id)
        except MitacError:
            pass   # 學生已經拿到回答。只是平台上多了一個臨時 Session，對話清單看不到它


def agent_not_found(client, agents: dict, name: str, app_id: int | None = None) -> PageQuestionError:
    """找不到這個名字的 agent，並說出可以用哪些。app_id 是剛才找不到的 App，不可以再建議它。"""
    others = [agent for agent in agents["agents"] if app_id is None or agent["app_id"] != app_id]
    try:
        visible = {app["id"] for app in client.list_apps(agents["space_id"])}
        others, label = [agent for agent in others if agent["app_id"] in visible], "目前可以用"
    except MitacError:   # 不知道這個帳號看得到哪些 App
        label = "名單裡有"
    names = "、".join(agent["name"] for agent in others)
    rest = f"{label}：{names}。" if names else "目前沒有可以用的 agent，請打開「Agent 設定」。"
    return PageQuestionError("agent_not_found", f"找不到「{name}」，{rest}")
