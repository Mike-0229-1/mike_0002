// Step 2 of the 連線設定, the list below: the agents of this project (docs/design/make-agent.md, sections 3 and 15.1).
// The buttons open the 確認視窗 (agent-window.js). settings.js holds SET and draws the step.

function projectAgents(){
  const ready = !!STATUS.logged_in && !STATUS.list_error;   // without a login the list is only to look at
  const firstUnused = (SET.project || []).findIndex(a => !a.used);   // the backend puts them last
  const rows = (SET.project || []).map((a, i) => projectRow(a, i, ready, i === firstUnused)).join("");
  return `<div class="sethead"><h3>Agent 設定</h3>
      <button class="save small" id="make-agent" onclick="makeAgent()" ${ready && SET.window.url ? "" : "disabled"}>＋ 建立 agent</button></div>
    ${SET.window.problem ? `<div class="note">${esc(SET.window.problem)}</div>` : ""}
    <p class="talk-why" ${SENDING ? "" : "hidden"}>${esc(waitToSwitch())}</p>
    ${SET.projectNote ? `<div class="note">${esc(SET.projectNote)}${projectDetails("", SET.projectDetails)}</div>` : ""}
    ${rows ? `<ul class="made">${rows}</ul>`
      : SET.project === null ? `<p class="meta">讀取中&hellip;</p>`
      : `<p class="nobody">還沒有 agent。按「＋ 建立 agent」，或在上面選一個。</p>`}${otherPages(ready)}`;
}

const projectDetails = (key, details) =>
  detailsBox(details, SET.projectOpen[key], `SET.projectOpen[${JSON.stringify(key)}] = this.open`);

// A button of a.buttons. A connected agent has no file, so its name says which one it is.
function openRowWindow(i, n){
  const a = SET.project[i], one = a.buttons[n];
  openAgentWindow(one.do, a.file, a.file === null ? {name: a.name, want: one.want} : {});
}

// Two agents with the same name show their numbers, in the lists and in the menu of the chat (docs/design/make-agent.md,
// sections 3.3 and 7.8). It gives HTML.
function numberOf(a){
  const all = [...(SET.project || []), ...(SET.space ? SET.space.agents : []), ...PARTNER.agents, ...(PARTNER.partner ? [PARTNER.partner] : [])];
  const isTwo = isNumber(a.agent_id) && all.some(other => other.name === a.name && isNumber(other.agent_id) && other.agent_id !== a.agent_id);
  return isTwo ? ` <span class="no">編號 ${esc(a.agent_id)}</span>` : "";
}
const isNumber = value => typeof value === "number";   // an old 名單 has no number of the agent

// a.buttons: what the backend allows for this state. Its text and its "do" are for openAgentWindow().
function projectRow(a, i, ready, firstUnused){
  const isMain = (one, n) => a.file === null ? n === 0 : one.do === "send";
  const change = main => a.buttons.map((one, n) => isMain(one, n) !== main ? "" :
    `<button class="save ${main ? "" : "ghost "}small${one.do === "delete" ? " del" : ""}" id="agent-${esc(one.do)}-${esc(a.file ?? `${one.want}-${a.name}`)}"
      onclick="openRowWindow(${i}, ${n})" ${SET.window.url ? "" : "disabled"}>${esc(one.text)}</button>`).join("");
  const talk = a.can_chat ? `<button class="save ghost small talk" onclick="talkTo(SET.project[${i}])" ${busy() ? "disabled" : ""}>和它聊</button>` : "";
  const login = !STATUS.logged_in && (a.buttons.length || a.can_chat)
    ? `<button class="save ghost small nologin" onclick="goToLogin()">先登入</button>` : "";
  const buttons = (ready ? change(true) + talk + change(false) : login)
    + (a.to_copy ? `<button class="save ghost small nologin" onclick="copyForAgent(this, SET.project[${i}].to_copy)">複製給 Coding Agent</button>` : "");
  return `<li>${firstUnused ? `<p class="sub">還沒有網頁用到</p>` : ""}<span class="who">${esc(a.name)}</span>${
      numberOf(a)}${
      a.other_project ? ` <span class="no">（別的專案做的）</span>` : ""}${a.label ? ` <span class="badge">${esc(a.label)}</span>` : ""}
    ${a.purpose ? `<p class="does">${esc(a.purpose)}</p>` : ""}
    ${[a.text, ...a.notes].filter(Boolean).map(text => `<p class="small">${esc(text)}</p>`).join("")}
    ${pagesOfAgent(a)}
    ${a.rename ? `<div class="note">${esc(a.rename.text)}<div class="row"><button class="save ghost small nologin" id="rename-${esc(a.file || a.name)}"
      onclick="copyForAgent(this, SET.project[${i}].rename.say)">複製給 Coding Agent 的話</button></div></div>` : ""}
    ${projectDetails(a.file || a.name, a.details)}
    ${buttons ? `<div class="row">${buttons}</div>` : ""}</li>`;
}

// 先登入: go to step 1. Nothing starts by itself after the login.
function goToLogin(){
  const field = document.getElementById(document.getElementById("f-email")?.value ? "f-pass" : "f-email");
  field?.scrollIntoView({block: "center"});
  field?.focus({preventScroll: true});
}

async function copyForAgent(button, text){
  const label = button.textContent;
  button.textContent = await copyText(text) ? "已複製" : "複製不了，請自己選取文字";
  setTimeout(() => { button.textContent = label; }, 2000);
}

function renderProjectAgents(){
  const box = document.getElementById("project-agents");
  if (box && STATUS) keepFocus(box, () => { box.innerHTML = projectAgents(); });
}

// During a reply nobody can change the agent of the chat. dock.js calls this when that changes.
function syncTalkButtons(){
  document.querySelectorAll("#project-agents .talk, #space-agents .talk").forEach(button => { button.disabled = busy(); });
  document.querySelectorAll("#project-agents .talk-why").forEach(text => {
    text.hidden = !SENDING; text.textContent = waitToSwitch();
  });
}

// Read the list again: first from the files, then with what the platform says. Call it after each change of an agent.
let PROJECT_READ = 0;   // only the newest read may show its answer
let PROJECT_CHECK = null;   // the last question to the platform
// query: "" uses the answers that VCStage has. "?opened=1" and "?again=1": server.py, check_project_agents.
async function loadProjectAgents(query = ""){
  const read = ++PROJECT_READ;
  const show = (r, failed) => {
    if (read !== PROJECT_READ) return false;
    if (r.ok){ SET.project = r.data.agents; SET.window = r.data.window; SET.pages = r.data.pages; }
    SET.projectNote = r.ok ? r.data.note || "" : failed;
    SET.projectDetails = r.data.details || null;
    renderProjectAgents();
    return r.ok;
  };
  const files = await getJSON("/api/project-agents");
  if (files.ok && read === PROJECT_READ) SET.projectFiles = files.data.agents;
  if (!show(files, files.data.error || "讀不到清單。") || !STATUS || !STATUS.logged_in || files.data.error) return;
  if (read === PROJECT_READ && files.data.space) showSpaceAgents(files);
  PROJECT_CHECK = getJSON("/api/project-agents/check" + query);
  const checked = await PROJECT_CHECK;
  if (read === PROJECT_READ && checked.status === 401) return handleAuthFail(checked);
  if (read === PROJECT_READ) showSpaceAgents(checked);
  show(checked, "現在連不到平台，所以先照專案裡的檔案顯示。");
  renderWhoBar(); loadPartnerTools();
  if (PARTNER_GONE && !SENDING) syncChatLog();   // it lists who can take over
}

// agents-change of the stage events: a file of the agents changed, or a page asks another agent now.
// It reads only the files. What the platform said about a row stays, as long as the files say the same about it.
let FILES_CHANGE = 0;
async function projectFilesChanged(){
  if (LOCAL_URL || !STATUS) return;
  readGoneAgain();
  await syncAgent();   // the 聊天對象 can be another one
  if (!SETTINGS_OPEN || !STATUS) return;   // openSettings() reads the list again
  await PROJECT_CHECK;
  const read = PROJECT_READ, change = ++FILES_CHANGE;
  const [files, list] = await Promise.all([getJSON("/api/project-agents"), getJSON("/api/agents")]);
  if (read !== PROJECT_READ || change !== FILES_CHANGE || !files.ok) return;   // a newer read has the new files
  const rows = files.data.agents;
  SET.project = rows.map(withPlatformAnswer);
  SET.projectFiles = rows; SET.pages = files.data.pages; SET.window = files.data.window;
  if (files.data.space) SET.space = {...files.data.space, agents: files.data.space.agents.map(withSpaceNotes)};
  if (!SET.dirty && list.ok && list.data.list){ SET.list = list.data.list; setDrafts(savedDrafts()); }
  renderSettings();
  renderProjectAgents(); renderSpaceAgents();   // also while the student types above the list
}

const PAGE_FIELDS = ["used", "pages", "unnamed_pages", "maybe_pages", "unloaded_files", "rename"];
const isSameAgent = (one, other) => one.file || other.file ? one.file === other.file : one.name === other.name && one.app_id === other.app_id;
const withoutPages = row => JSON.stringify(Object.entries(row).filter(([field]) => !PAGE_FIELDS.includes(field)));

function withPlatformAnswer(row){
  const before = SET.projectFiles.find(a => isSameAgent(a, row)), shown = (SET.project || []).find(a => isSameAgent(a, row));
  if (!before || !shown || withoutPages(before) !== withoutPages(row)) return row;
  return {...shown, ...Object.fromEntries(PAGE_FIELDS.map(field => [field, row[field]]))};
}
