// Agent settings, shown inside the chat dock: 4 steps.
// Login, pick the agents of this project, authorize MCP 工具 and API tools, test.

const SET = {spaces: null, auth: null, loginMsg: "",
             apps: null, appsFor: null, appsErr: "",   // the Apps of the Space appsFor
             list: null,   // the agent 名單 in agents.json; null = none yet
             checks: [],   // can this account use the App of each saved agent (/api/agents/check)
             rebuild: false,   // 重新建立名單 was clicked: the next 儲存 keeps the broken agents.json as a .bak file
             project: null, projectNote: "",   // the agents of this project (/api/project-agents); null = not read yet
             projectDetails: null,   // the 詳細內容 of projectNote
             projectOpen: {},   // which 詳細內容 of the list the student opened: the file or the name of the agent, "" for the note
             window: {url: null, problem: ""},   // the 確認視窗, or why there is none
             drafts: [], dirty: false,   // step 2 as the student edits it; dirty: not saved yet
             selMsg: "", selOk: false,
             revoke: null,   // {key: "mcp:3", busy}: the tool whose 撤銷授權 was clicked once; null = none
             revokeMsg: "",
             testState: "idle", testText: "", testErr: "", testDetails: null, testOpen: false,
             form: null};   // {base, email} typed in a failed login; STATUS stays what the server says

function isConfigured(){
  return STATUS && STATUS.logged_in && STATUS.space_id && STATUS.app_id;
}

// tool: a small button at the right end of the title, e.g. 重新檢查 in step 3
function stepCard(n, title, body, {locked = false, ok = false, tool = ""} = {}){
  return `<div class="card ${locked ? "locked" : ""} ${ok ? "ok" : ""}">
    <h2><span class="num">${n}</span>${title}${tool ? `<span class="cardtool">${tool}</span>` : ""}</h2>${body}</div>`;
}

function loginStep(){
  const s = STATUS;
  if (s.logged_in) return stepCard(1, "登入 Agent Builder",
    `<p>已登入：<b>${esc(s.email)}</b>（${esc(s.base_url)}）</p>
     <div class="row" style="margin-top:10px"><button class="save ghost" onclick="doLogout()">用別的帳號登入</button></div>`,
    {ok: true});
  const form = SET.form || {base: s.base_url, email: s.email};
  const restarted = s.email && !SET.loginMsg
    ? `<div class="note">程式重新啟動後，密碼不會保留。請再輸入一次密碼。</div>` : "";
  return stepCard(1, "登入 Agent Builder", `${restarted}
    <div class="fld">Base URL（平台網址）<input id="f-base" value="${esc(form.base)}"
      placeholder="${s.mock ? "模擬模式可以隨便填" : "例：http://172.16.36.62"}"></div>
    <div class="fld">Email<input id="f-email" value="${esc(form.email)}" autocomplete="username"></div>
    <div class="fld">密碼（只放在這台電腦的記憶體，不會存檔）
      <input id="f-pass" type="password" autocomplete="current-password" onkeydown="if(event.key==='Enter')doLogin()"></div>
    <button class="save" id="b-login" onclick="doLogin()">登入</button>
    ${SET.loginMsg ? `<div class="msgline err">${esc(SET.loginMsg)}</div>` : ""}`);
}

// ---------- step 2: the agent 名單 (docs/design/page-question.md, section 5)
// SET.drafts holds what the student sees and types. Only 儲存 writes agents.json.
const draftOf = a => ({old_name: a.name, name: a.name, purpose: a.purpose, app_id: a.app_id, app_name: a.app_name,
                       is_default: a.name === SET.list.default});
// The agents of the saved list. In another Space they keep their names, and the student chooses an App for each one.
const inSavedSpace = () => !!SET.list && String(SET.list.space_id) === String(SET.appsFor);
const savedDrafts = () => !SET.list ? [] :
  SET.list.agents.map(draftOf).map(d => inSavedSpace() ? d : {...d, app_id: null});
const newDraft = app => ({old_name: null, name: app.name, purpose: "", app_id: app.id, app_name: app.name, is_default: false});

function setDrafts(drafts){
  SET.drafts = drafts;
  if (drafts.length === 1) drafts[0].is_default = true;   // the only agent is the default
}

const isRenamed = d => d.old_name !== null && d.name.trim() !== d.old_name;
const RENAME_NOTE = "網頁可能還在用舊名字，請 Coding Agent 一起改。";

// What the platform says about the App of this agent. Only for a saved App, not for a new choice.
const checkOf = d => inSavedSpace() && d.app_id !== null && SET.checks.find(c => c.app_id === d.app_id);
const APP_PROBLEM = {no_access: "你的帳號不能用", not_found: "找不到這個 App"};

function appProblem(d, i){
  if (d.app_id === null) return `<div class="note">還沒有選 App。請選一個自己的 App。</div>`;
  const check = checkOf(d);
  if (!check) return "";
  if (APP_PROBLEM[check.state])
    return `<div class="note"><b>${APP_PROBLEM[check.state]}</b>。請選一個自己的 App 代替，名字和用途不用改。</div>`;
  // The same id can be another App on another platform. It can also be a new name of the same App: only remind.
  if (check.app_name && check.app_name !== d.app_name)
    return `<div class="note">這個 App 在平台上叫「${esc(check.app_name)}」，名單裡寫的是「${esc(d.app_name)}」。請確認是不是同一個 App。
      <button class="save ghost small" onclick="confirmApp(${i})">是同一個</button></div>`;
  return "";
}

// An agent of the list can get another App. Its name stays, so the page code stays the same.
function appPicker(d, i){
  if (d.old_name === null || !SET.apps || !SET.apps.length) return "";
  const known = SET.apps.some(app => app.id === d.app_id);
  return `<div class="fld">App<select onchange="pickApp(${i}, this.value)">
    ${known ? "" : `<option value="">請選擇</option>`}${SET.apps.map((app, n) =>
      `<option value="${n}" ${app.id === d.app_id ? "selected" : ""}>${esc(app.name)}（${esc(app.id)}）</option>`).join("")}
    </select></div>`;
}

// The fields of one agent. i is its place in SET.drafts.
function agentFields(d, i){
  const only = SET.drafts.length === 1;
  return `<div class="agentfields">${appProblem(d, i)}${appPicker(d, i)}
    <div class="fld">名字<input type="text" value="${esc(d.name)}" oninput="editDraft(${i}, 'name', this)"></div>
    <div class="note" id="renamed-${i}" ${isRenamed(d) ? "" : "hidden"}>${RENAME_NOTE}</div>
    <div class="fld">用途（建議填，Coding Agent 看用途選 agent）<input type="text" value="${esc(d.purpose)}"
      placeholder="例：用海盜的口氣和客人聊天" oninput="editDraft(${i}, 'purpose', this)"></div>
    <label class="pick"><input type="radio" name="f-default" onchange="pickDefault(${i})"
      ${d.is_default ? "checked" : ""} ${only ? "disabled" : ""}>預設 agent（沒有寫名字的網頁問這一個）</label></div>`;
}

function agentRows(){
  const fieldsOf = wanted => SET.drafts.map((d, i) => wanted(d) ? agentFields(d, i) : "").join("");
  const apps = SET.apps || [];   // no Apps: this account cannot use the Space
  const rows = apps.map((app, n) => {
    const fields = fieldsOf(d => d.app_id === app.id);
    return `<li><label class="pick"><input type="checkbox" ${fields ? "checked" : ""}
      onchange="toggleApp(${n}, this.checked)">${esc(app.name)}（${esc(app.id)}）</label>${fields}</li>`;
  });
  // An agent of the list whose App is not in this Space's App list stays, until the student takes it out.
  const missing = [];
  SET.drafts.forEach((d, i) => {
    if (apps.some(app => app.id === d.app_id)) return;
    missing.push(`<li><label class="pick"><input type="checkbox" checked onchange="removeDraft(${i})">${
      d.app_id === null ? esc(d.name) : `${esc(d.app_name)}（${esc(d.app_id)}）`}</label>${agentFields(d, i)}</li>`);
  });
  return [...missing, ...rows].join("");   // the agents that need an App come first
}

function selectStep(){
  const s = STATUS, title = "選擇這個專案的 agent";
  if (s.list_error && !SET.rebuild) return stepCard(2, title, `<p class="msgline err">${esc(s.list_error)}</p>
    <p class="msgline">修好 <code>agents.json</code> 以後，按「重新讀取」。也可以${s.logged_in ? "" : "先登入，再"}按「重新建立名單」，重新選一次 agent。</p>
    <div class="row" style="margin-top:10px"><button class="save ghost" onclick="rereadList()">重新讀取</button>
      <button class="save ghost" onclick="startRebuild()" ${s.logged_in ? "" : "disabled"}>重新建立名單</button></div>`);
  const locked = !s.logged_in;
  let body;
  if (locked) body = `<p>先完成第 1 步。</p>`;
  else if (SET.spaces === null) body = `<p class="meta">讀取中&hellip;</p>`;
  else if (!SET.spaces.length) body = `<p class="msgline err">這個帳號看不到任何 Space，請問老師群組授權。</p>`;
  else {
    const opts = SET.spaces.map(i =>
      `<option value="${esc(i.id)}" ${String(i.id) === String(SET.appsFor) ? "selected" : ""}>${esc(i.name)}（${esc(i.id)}）</option>`);
    body = `<div class="fld">Space<select id="f-space" onchange="pickSpace(this.value)">
      <option value="">請選擇</option>${opts.join("")}</select></div>`;
    if (SET.appsErr) body += `<div class="msgline err">${esc(SET.appsErr)}</div>`
      + (SET.drafts.length ? `<ul class="agentlist">${agentRows()}</ul>` : "");   // only to look at: no 儲存
    else if (SET.appsFor && SET.apps === null) body += `<p class="meta">讀取中&hellip;</p>`;
    else if (SET.appsFor){
      const rows = agentRows();
      body += rows ? `<p>勾選這個專案要用的 agent，再給每一個取名字。</p><ul class="agentlist">${rows}</ul>
        <button class="save" onclick="saveAgents()">儲存</button>`
        : `<p>這個 Space 還沒有 App。請先在 Agent Builder 做一個 agent。</p>`;
    }
    if (SET.rebuild) body = `<div class="note">正在重新建立名單。按「儲存」以前，壞掉的 agents.json 不會變。儲存時，它會改名留著。
      <button class="save ghost small" onclick="rereadList()">取消</button></div>${body}`;
    if (SET.selMsg) body += `<div class="msgline ${SET.selOk ? "okm" : "err"}">${esc(SET.selMsg)}</div>`;
  }
  // The list of the agents of this project has its own box, so it can change while the student types above it.
  const project = `<div id="project-agents">${projectAgents()}</div>`;
  const problem = SET.checks.some(c => String(c.app_id) === s.app_id && APP_PROBLEM[c.state]);   // of the 聊天對象
  return stepCard(2, title, body + project, {locked, ok: !locked && s.space_id && s.app_id && !problem});
}

// ---------- step 2, below the ticks: the agents of this project (docs/design/make-agent.md, sections 3 and 15.1)
// The buttons open the 確認視窗 (agent-window.js).
function projectAgents(){
  const ready = !!STATUS.logged_in && !STATUS.list_error;   // without a login the list is only to look at
  const rows = (SET.project || []).map((a, i) => projectRow(a, i, ready)).join("");
  return `<div class="sethead"><h3>Agent 設定</h3>
      <button class="save small" id="make-agent" onclick="makeAgent()" ${ready && SET.window.url ? "" : "disabled"}>＋ 建立 agent</button></div>
    ${SET.window.problem ? `<div class="note">${esc(SET.window.problem)}</div>` : ""}
    <p class="talk-why" ${SENDING ? "" : "hidden"}>${esc(waitToSwitch())}</p>
    ${SET.projectNote ? `<div class="note">${esc(SET.projectNote)}${projectDetails("", SET.projectDetails)}</div>` : ""}
    ${rows ? `<ul class="made">${rows}</ul>`
      : SET.project === null ? `<p class="meta">讀取中&hellip;</p>`
      : `<p class="nobody">還沒有 agent。按「＋ 建立 agent」，或在上面選一個。</p>`}`;
}

const projectDetails = (key, details) =>
  detailsBox(details, SET.projectOpen[key], `SET.projectOpen[${JSON.stringify(key)}] = this.open`);

function projectRow(a, i, ready){
  const buttons = !ready ? "" :
    (a.can_continue ? `<button class="save small" onclick="continueAgent(SET.project[${i}].file)" ${SET.window.url ? "" : "disabled"}>繼續</button>` : "")
    + (a.can_chat ? `<button class="save ghost small talk" onclick="talkTo(SET.project[${i}])" ${busy() ? "disabled" : ""}>和它聊</button>` : "");
  return `<li><span class="who">${esc(a.name)}</span>${a.label ? ` <span class="badge">${esc(a.label)}</span>` : ""}
    ${a.purpose ? `<p class="does">${esc(a.purpose)}</p>` : ""}
    ${[a.text, ...a.notes].filter(Boolean).map(text => `<p class="small">${esc(text)}</p>`).join("")}
    ${projectDetails(a.file || a.name, a.details)}
    ${buttons ? `<div class="row">${buttons}</div>` : ""}</li>`;
}

function renderProjectAgents(){
  const box = document.getElementById("project-agents");
  if (box && STATUS) keepFocus(box, () => { box.innerHTML = projectAgents(); });
}

// A new render makes new buttons. The one with the focus gets it back, so the keyboard stays in its place.
function keepFocus(box, render){
  const all = () => [...box.querySelectorAll("button, summary")];
  const at = all().indexOf(document.activeElement), text = at < 0 ? "" : document.activeElement.textContent;
  render();
  const same = at < 0 ? null : all()[at];
  if (same && same.textContent === text) same.focus();
}

// During a reply nobody can change the agent of the chat. dock.js calls this when that changes.
function syncTalkButtons(){
  document.querySelectorAll("#project-agents .talk").forEach(button => { button.disabled = busy(); });
  document.querySelectorAll("#project-agents .talk-why").forEach(text => {
    text.hidden = !SENDING; text.textContent = waitToSwitch();
  });
}

// Read the list again: first from the files, then with what the platform says. Call it after each change of an agent.
let PROJECT_READ = 0;   // only the newest read may show its answer
async function loadProjectAgents(){
  const read = ++PROJECT_READ;
  const show = (r, failed) => {
    if (read !== PROJECT_READ) return false;
    if (r.ok){ SET.project = r.data.agents; SET.window = r.data.window; }
    SET.projectNote = r.ok ? r.data.note || "" : failed;
    SET.projectDetails = r.data.details || null;
    renderProjectAgents();
    return r.ok;
  };
  const files = await getJSON("/api/project-agents");
  if (!show(files, files.data.error || "讀不到清單。") || !STATUS || !STATUS.logged_in || files.data.error) return;
  const checked = await getJSON("/api/project-agents/check");
  if (read === PROJECT_READ && checked.status === 401) return handleAuthFail(checked);
  show(checked, "現在連不到平台，所以先照專案裡的檔案顯示。");
  renderWhoBar();
}

// The state of one tool, from the server's check (docs/adr/0003):
// ok 正常 | none 未授權 | expired 授權失效 | broken 工具故障 | unknown 已授權過 (the check could not run)
const AUTH_STATE = {
  ok:      {label: "正常"},
  none:    {label: "未授權", link: "授權"},
  expired: {label: "授權失效", link: "重新授權", say: "平台還記得你授權過，但這個授權已經不能用了。請重新授權。"},
  broken:  {label: "工具故障", say: "這個工具的伺服器出錯了，或連不到。請告訴老師。"},
  unknown: {label: "已授權過", link: "重新授權", say: "無法確認授權還能不能用。如果 agent 用不了這個工具，請重新授權。"},
};
const authStateOf = l => l.state || (l.connected ? "unknown" : "none");

// 撤銷授權, for every tool with an authorization record (connected). The state is not enough:
// a tool that needs no authorization can check as 正常 with no record, and there is nothing to revoke.
// The first click turns the button into 確定撤銷？; the second click revokes.
function revokeButton(kind, l){
  if (!l.connected) return "";
  const key = `${kind}:${l.id}`, r = SET.revoke && SET.revoke.key === key ? SET.revoke : null;
  const busy = SET.revoke && SET.revoke.busy;   // one revoke at a time
  if (!r) return `<button class="authrevoke" onclick="askRevoke('${key}')" ${busy ? "disabled" : ""}>撤銷授權</button>`;
  return r.busy ? `<button class="authrevoke sure" disabled>撤銷中…</button>`
    : `<button class="authrevoke sure" onclick="doRevoke('${kind}', ${Number(l.id)})">確定撤銷？</button>
       <button class="authrevoke" onclick="askRevoke(null)">取消</button>`;
}

// One group of authorization links: the MCP 工具 (kind "mcp") or the API tools (kind "api").
function authGroup(title, kind, items){
  if (!items.length) return "";
  return `<div class="authgrp"><div class="authh">${title}</div><ul class="authlist">${items.map(l => {
    const key = authStateOf(l), st = AUTH_STATE[key];
    const badge = !st.label ? "" : key === "ok" ? `<span class="authok">${st.label}</span>`
                : `<span class="authbadge ${key}">${st.label}</span>`;
    const link = st.link ? `<a class="authgo" href="${esc(l.url)}" target="_blank" rel="noopener">${st.link}</a>` : "";
    return `<li><span class="authname">${esc(l.name)}</span>${badge}${link}${revokeButton(kind, l)}
      ${st.say ? `<span class="authsay">${st.say}</span>` : ""}</li>`;
  }).join("")}</ul></div>`;
}

function authStep(){
  const s = STATUS, locked = !(s.logged_in && s.space_id);   // it needs no agent
  const a = SET.auth;
  let body, ok = false;
  if (locked) body = `<p>先完成第 1、2 步。</p>`;
  else if (!a) body = `<p class="meta">檢查授權中&hellip;</p>`;
  else if (a.error) body = `<p class="msgline err">${esc(a.error)}</p>`;
  else {
    const all = [...a.mcp, ...a.api];
    ok = all.length > 0 && all.every(l => authStateOf(l) === "ok");
    body = !all.length
      ? `<p>這個 Space 沒有要你授權的 MCP 工具或 API 工具。</p>
         <p class="meta">你的 agent 要用 MCP 改這個專案。如果老師說要授權，但這裡是空的，請問老師。</p>`
      : `${authGroup("MCP 工具", "mcp", a.mcp)}${authGroup("API 工具", "api", a.api)}`;
    if (SET.revokeMsg) body += `<div class="msgline err">${esc(SET.revokeMsg)}</div>`;
  }
  const tool = locked ? "" : a ? `<button class="save ghost small" onclick="loadAuth(this)">重新檢查</button>`
                               : `<button class="save ghost small" disabled>檢查中…</button>`;
  return stepCard(3, "授權 MCP 和 API 工具", body, {locked, ok, tool});
}

function testStep(){
  const s = STATUS, locked = !(s.logged_in && s.space_id && s.app_id);
  const running = SET.testState === "running";
  const out = SET.testState === "idle" ? "" :
    `<div class="testout">${esc(SET.testText)}${running ? '<span class="caret"></span>' : ""}</div>
     ${SET.testErr ? `<div class="msgline err">${esc(SET.testErr)}</div>` : ""}
     ${detailsBox(SET.testDetails, SET.testOpen, "SET.testOpen = this.open")}`;
  return stepCard(4, "測試",
    `<p>送出「請用一句話介紹你自己」，看看${s.agent ? `「${esc(s.agent)}」` : " agent "}有沒有回答。</p>
     <button class="save" onclick="doTest()" ${running || locked ? "disabled" : ""}>${running ? "等待回覆中…" : "送出測試訊息"}</button>${out}`,
    {locked, ok: SET.testState === "ok"});
}

function doneCard(){
  if (SET.testState !== "ok") return "";
  return `<div class="card done"><h2>設定完成</h2>
    <p>現在可以和你的 agent 對話。agent 改了 <code>stage/</code> 裡的檔案，中間的舞台會自動更新。</p>
    <div class="row" style="margin-top:10px"><button class="save" onclick="closeSettings()">開始對話</button></div></div>`;
}

function renderSettings(){
  const el = document.getElementById("settings");
  if (!STATUS){
    el.innerHTML = `<div class="card"><p>連不到本機程式。請確認終端機裡的程式還在執行，再按 F5 重新整理。</p></div>`;
    return;
  }
  if (!document.getElementById("set-1"))
    el.innerHTML = [1, 2, 3, 4, 5].map(n => `<div id="set-${n}"></div>`).join("");
  [loginStep, selectStep, authStep, testStep, doneCard].forEach((step, n) => {
    const box = document.getElementById("set-" + (n + 1)), now = document.activeElement;
    // Steps 3 and 4 can finish while the student types a name in step 2. Do not take that field away.
    if (n === 1 && STATUS.logged_in && now && now.type === "text" && box.contains(now)) return;
    keepFocus(box, () => { box.innerHTML = step(); });
  });
}

// Load whatever the current step needs, then render.
async function refreshSettings(){
  await loadStatus();
  renderSettings();
  if (STATUS) loadProjectAgents();   // it asks the platform too: do not wait for it
  if (!STATUS || !STATUS.logged_in || (STATUS.list_error && !SET.rebuild)) return;
  if (SET.spaces === null){
    const r = await getJSON("/api/spaces");
    if (!r.ok) return handleAuthFail(r);
    SET.spaces = r.data.spaces;
  }
  if (!SET.dirty) await loadList();
  renderSettings();
  if (STATUS.space_id && !SET.auth) await loadAuth();
}

// Read agents.json again, and show it in step 2.
async function loadList(){
  const r = await getJSON("/api/agents");
  if (!r.ok) return;
  SET.list = r.data.list;
  if (STATUS.space_id && (SET.apps === null || String(SET.appsFor) !== STATUS.space_id)) await loadApps(STATUS.space_id);
  if (SET.dirty) return;   // the student changed something before this answer came
  // An old project has no list: start with the App that its chat uses now.
  const old = !SET.list && (SET.apps || []).find(app => String(app.id) === STATUS.app_id);
  setDrafts(old ? [newDraft(old)] : savedDrafts());
  if (SET.list) loadChecks();   // it asks the platform about each App: do not wait for it
}

async function loadChecks(){
  const r = await getJSON("/api/agents/check");
  SET.checks = r.ok ? r.data.agents : [];   // no answer: mark nothing
  renderSettings();
}

function handleAuthFail(r){
  if (r.status === 401){ SET.loginMsg = r.data.error || "登入已失效，請重新登入。"; resetLoginData(); }
  refreshSettings();
}
function resetLoginData(){
  Object.assign(SET, {spaces: null, apps: null, appsFor: null, appsErr: "", auth: null,
                      list: null, checks: [], rebuild: false, drafts: [], dirty: false, selMsg: "",
                      project: null, projectNote: ""});
}

// The one login call, for the settings step and the dock's re-login card.
// Returns the API answer; on success it resets the cached lists and STATUS.
async function submitLogin(base, email, password){
  const r = await postJSON("/api/login", {base_url: base, email, password});
  if (r.ok){
    SET.loginMsg = ""; SET.form = null; resetLoginData();
    await loadStatus();
    onLoginChanged();
  }
  return r;
}

async function doLogin(){
  const base = document.getElementById("f-base").value.trim();
  const email = document.getElementById("f-email").value.trim();
  const pass = document.getElementById("f-pass");
  const btn = document.getElementById("b-login");
  btn.disabled = true; btn.textContent = "登入中…";
  const r = await submitLogin(base || (STATUS.mock ? "http://mock.local" : ""), email, pass.value);
  pass.value = "";
  if (!r.ok){
    SET.loginMsg = r.data.error || "登入失敗。";
    SET.form = {base, email};
    renderSettings(); return;
  }
  await refreshSettings();
}

async function doLogout(){
  await postJSON("/api/logout");   // the server also forgets the Email
  resetLoginData(); SET.testState = "idle";
  await refreshSettings();
  onLoginChanged();
}

async function loadApps(spaceId){
  SET.apps = null; SET.appsFor = spaceId; SET.appsErr = "";
  if (!spaceId) return;
  const r = await getJSON("/api/apps?space_id=" + encodeURIComponent(spaceId));
  if (SET.appsFor !== spaceId) return;   // the student chose another Space before this answer came
  if (r.status === 401) return handleAuthFail(r);
  if (r.status === 403 || r.status === 404)
    SET.appsErr = (r.status === 403 ? "你的帳號不能用這個 Space。" : "找不到這個 Space。") + "請在上面選自己的 Space，再幫每個 agent 選 App。";
  else if (!r.ok) SET.appsErr = r.data.error || "讀不到 App。";
  else SET.apps = r.data.apps;
}

// The edits of step 2. They change only SET.drafts.
async function pickSpace(spaceId){
  SET.dirty = true; SET.selMsg = "";
  const loading = loadApps(spaceId);
  setDrafts(savedDrafts()); renderSettings();
  await loading; renderSettings();
}
function changeDrafts(drafts){ SET.dirty = true; SET.selMsg = ""; setDrafts(drafts); renderSettings(); }
function toggleApp(n, on){
  const app = SET.apps[n], rest = SET.drafts.filter(d => d.app_id !== app.id);
  if (!on) return changeDrafts(rest);
  const saved = savedDrafts().filter(d => d.app_id === app.id   // a second click brings the saved name back
    && !rest.some(other => other.old_name === d.old_name));   // not when that agent has another App now
  if (rest.some(d => d.is_default)) saved.forEach(d => { d.is_default = false; });
  changeDrafts([...rest, ...(saved.length ? saved : [newDraft(app)])]);
}
const changeDraft = (i, change) => changeDrafts(SET.drafts.map((d, n) => n === i ? {...d, ...change} : d));
function pickApp(i, n){   // the name and the purpose stay
  if (n !== "") changeDraft(i, {app_id: SET.apps[n].id, app_name: SET.apps[n].name});
}
const confirmApp = i => changeDraft(i, {app_name: checkOf(SET.drafts[i]).app_name});
const removeDraft = i => changeDrafts(SET.drafts.filter((_, n) => n !== i));
const pickDefault = i => changeDrafts(SET.drafts.map((d, n) => ({...d, is_default: n === i})));
function editDraft(i, field, input){   // no render here: the student types in this field
  SET.dirty = true; SET.drafts[i][field] = input.value;
  SET.selMsg = ""; document.querySelector("#set-2 .msgline")?.remove();   // 已儲存 is not true any more
  document.getElementById("renamed-" + i).hidden = !isRenamed(SET.drafts[i]);
}

async function saveAgents(){
  if (document.activeElement) document.activeElement.blur();
  const renamed = SET.drafts.some(isRenamed);
  const chosen = SET.drafts.find(d => d.is_default);
  if (!chosen && SET.drafts.length && !(SET.list && !SET.list.default)){   // a list without a default can stay so
    SET.selOk = false; SET.selMsg = "沒有儲存：還沒有選預設 agent。";
    renderSettings(); return;
  }
  const r = await postJSON("/api/agents", {space_id: Number(SET.appsFor), default: chosen ? chosen.name : "",
    agents: SET.drafts.map(({is_default, ...agent}) => agent), rebuild: SET.rebuild});
  SET.selOk = r.ok;
  SET.selMsg = !r.ok ? r.data.error || "儲存失敗。" : "已儲存到 agents.json。" + (renamed ? RENAME_NOTE : "")
    + (r.data.kept.length ? `「${r.data.kept.join("」、「")}」是這個專案做的，所以沒有拿掉，也沒有改。` : "")
    + (r.data.backup ? `壞掉的檔案留在 ${r.data.backup}。` : "");
  if (r.ok){ SET.dirty = false; SET.auth = null; SET.rebuild = false; }
  await syncAgent();   // the 聊天對象 can have a new name or another App, or it is gone
  await refreshSettings();
}

// Show an empty step 2. The broken agents.json stays as it is until 儲存.
async function startRebuild(){
  Object.assign(SET, {rebuild: true, dirty: true, list: null, checks: [], drafts: [],
                      apps: null, appsFor: null, appsErr: "", selMsg: ""});
  await refreshSettings();
}

async function rereadList(){
  SET.dirty = false; SET.rebuild = false; SET.selMsg = "";
  await syncAgent();
  await refreshSettings();
}

// The MCP 工具 and API tools of this Space, and whether each authorization still works.
// The server checks each one on the platform, so this takes a few seconds.
// "重新檢查" calls this again after the student authorized in the platform.
async function loadAuth(btn){
  if (btn){ btn.disabled = true; btn.textContent = "檢查中…"; }
  SET.revoke = null; SET.revokeMsg = "";
  const r = await getJSON("/api/oauth_links");
  if (r.status === 401) return handleAuthFail(r);
  SET.auth = r.ok ? r.data : {error: r.data.error || "讀不到要授權的工具。"};
  renderSettings();
}

// The first click on 撤銷授權 only asks. key null = 取消.
function askRevoke(key){
  if (SET.revoke && SET.revoke.busy) return;
  SET.revoke = key ? {key, busy: false} : null; SET.revokeMsg = "";
  renderSettings();
}

// Revoke one authorization on the platform, then check every tool again.
async function doRevoke(kind, id){
  SET.revoke = {key: `${kind}:${id}`, busy: true}; renderSettings();
  const r = await postJSON("/api/oauth_revoke", {kind, id});
  SET.revoke = null;
  if (r.status === 401) return handleAuthFail(r);
  SET.revokeMsg = r.ok ? "" : (r.data.error || "撤銷授權失敗。");
  if (r.ok){ SET.auth = null; renderSettings(); await loadAuth(); }
  else renderSettings();
}

async function doTest(){
  SET.testState = "running"; SET.testText = ""; SET.testErr = ""; SET.testDetails = null; SET.testOpen = false;
  renderSettings();
  let failed = false;
  await streamChat({message: "請用一句話介紹你自己", test: true}, ev => {
    if (ev.delta){ SET.testText += ev.delta; renderSettings(); }
    if (ev.error){ failed = true; SET.testErr = ev.error; SET.testDetails = ev.details; if (ev.code === "auth") resetLoginData(); }
  });
  SET.testState = failed || !SET.testText ? "err" : "ok";
  if (!failed && !SET.testText) SET.testErr = "agent 沒有回覆文字。請檢查 agent 的設定。";
  await refreshSettings();
  checkStage();
}
