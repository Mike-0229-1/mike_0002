// Step 2 of the 連線設定, the list above: the Apps of the Space, and the agent 名單 that the student edits
// (docs/design/page-question.md, section 5). settings.js holds SET and draws the step.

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
