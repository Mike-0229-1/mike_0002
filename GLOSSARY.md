# VCStage

A student project template: the student builds a page on the stage, and the student's
Agent Builder agent helps by chat.

## Language

**Session**:
One conversation between the student and the student's agent. The Agent Builder platform keeps it, and the agent remembers everything said in it.
_Avoid_: 對話檔, session file, chat

**對話記錄** (chat history):
The messages of one Session as the student sees them: only the student's text and the agent's text.
_Avoid_: log, transcript, events

**agent 動態** (agent activity):
One short line that tells what the Remote Agent does now while it replies, such as 思考中 or 正在使用：登記點心. It is never the agent's full thinking text, and it is not part of the 對話記錄.
_Avoid_: 思考過程, thinking, log

**停止** (stop):
The student ends a reply on the screen before the reply is done. The student's message stays in the Session, and the agent does not see the reply as an answer.
_Avoid_: 取消, cancel, 中斷

**對話清單** (Session list):
The Sessions of the student with the 預設 agent, newest first. A 網頁提問 is never in it.
_Avoid_: history list, 歷史紀錄

**授權** (authorization):
The student's consent on the platform that lets the agent use one MCP 工具 or API tool with the student's account.
_Avoid_: 連線, connection, login

**授權狀態** (authorization state):
Whether one authorization works now. One of: 正常, 未授權 (no authorization), 授權失效 (an authorization that no longer works), 工具故障 (the authorization works but the tool does not), 已授權過 (an authorization exists, but nobody could check it).
_Avoid_: 已授權 (it does not tell if the authorization works)

**連線狀態** (connection state):
Whether the student can chat with the Remote Agent now. The chip at the top of the chat shows it. One of: 已連線, 檢查連線中, 連不到 Agent Builder, agent 有問題, 無法確認 agent, 需要登入, 尚未設定, 連不到本機程式, 不能在這台電腦聊天 (the browser did not open VCStage at the local address of its own computer). Only 已連線 means that the platform and the chosen App answered.
_Avoid_: 授權 (that is one tool, not the platform)

**MCP 工具** (MCP tool):
One MCP server in the student's Space that the agent can use. The platform calls it "MCP Server".
_Avoid_: MCP Server

**我的工具** (my tool):
One tool that the student owns in this project: one Python function that does one job, such as 登記點心. The Remote Agent and the Coding Agent can both use it, and it runs only on the student's computer.
_Avoid_: MCP 工具 (that is a whole MCP server on the platform), Local Tool (that is a tool of VansPod), 外掛, plugin

**試用** (try-out):
One run of a 我的工具 that the student starts on the 我的工具 page, with values that the student fills in. No agent takes part. It is a real run, so it can change the student's data.
_Avoid_: 測試, 預覽, preview, dry run

**上一版** (previous version):
The program of a 我的工具 that the last save or restore on the 我的工具 page replaced. A program that cannot be used does not become the 上一版: after a save, the older 上一版 stays. Each tool has at most one. A change by the Coding Agent makes no 上一版.
_Avoid_: 備份, backup, 歷史版本

**工具連線** (tool connection):
What VCStage last saw of the path from VansPod to the 我的工具 of this project. When this VCStage gives the tools to VansPod, it starts as 還沒接通 at each start, and a failed test sets it back. A test that gives no result does not set it back. One of: 已接通, 還沒接通, 沒有啟動 (this VCStage does not give the tools to VansPod). 已接通 tells about the last time, not about this moment.
_Avoid_: 連線狀態 (that is the chat with the Remote Agent), 授權狀態

**Remote Agent**:
An agent the student builds in Agent Builder. One project can use several. It runs on the platform, and it reaches the student's computer only through the Local Tools of vans-mcp-server and VansPod.
_Avoid_: 平台 agent, App Agent, 你的 agent, AI ①

**agent 名單** (agent list):
The Remote Agents that this project can use. The student gives each one a name, and can add a purpose.
_Avoid_: agent 設定檔, roster, App 清單 (that is all Apps of the Space)

**預設 agent** (default agent):
The one Remote Agent in the agent 名單 that the chat on the right uses. A 網頁提問 with no name also goes to it.
_Avoid_: 主要 agent, 目前的 agent

**網頁提問** (page question):
One question from the student's page to one Remote Agent. The agent remembers nothing from an earlier 網頁提問, and the question is not in the 對話清單.
_Avoid_: 網頁聊天, 對話, chat

**Coding Agent**:
The AI coding tool on the student's computer that writes the stage code for the student.
_Avoid_: AI 寫程式工具, AI ②, Remote Agent

**Migration** (資料表改動檔):
One numbered SQL file that makes one change to the tables of the database, with any rows the project needs from the start. Together, the Migrations in number order make the whole database from nothing.
_Avoid_: 修改單, 表格改動檔, schema file, seed.sql
