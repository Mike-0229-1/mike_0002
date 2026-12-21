// Step 2 of the 連線設定, the list below: the agents of this project (docs/design/make-agent.md, sections 3 and 15.1).
// The buttons open the 確認視窗 (agent-window.js). settings.js holds SET and draws the step.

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

// a.buttons: what the backend allows for this state. Its text and its "do" are for openAgentWindow().
function projectRow(a, i, ready){
  const change = main => a.buttons.filter(one => (one.do === "send") === main).map(one =>
    `<button class="save ${main ? "" : "ghost "}small" id="agent-${esc(one.do)}-${esc(a.file)}"
      onclick="openAgentWindow('${esc(one.do)}', SET.project[${i}].file)" ${SET.window.url ? "" : "disabled"}>${esc(one.text)}</button>`).join("");
  const talk = a.can_chat ? `<button class="save ghost small talk" onclick="talkTo(SET.project[${i}])" ${busy() ? "disabled" : ""}>和它聊</button>` : "";
  const login = !STATUS.logged_in && (a.buttons.length || a.can_chat)
    ? `<button class="save ghost small nologin" onclick="goToLogin()">先登入</button>` : "";
  const buttons = (ready ? change(true) + talk + change(false) : login)
    + (a.to_copy ? `<button class="save ghost small nologin" onclick="copyForAgent(this, SET.project[${i}].to_copy)">複製給 Coding Agent</button>` : "");
  return `<li><span class="who">${esc(a.name)}</span>${a.label ? ` <span class="badge">${esc(a.label)}</span>` : ""}
    ${a.purpose ? `<p class="does">${esc(a.purpose)}</p>` : ""}
    ${[a.text, ...a.notes].filter(Boolean).map(text => `<p class="small">${esc(text)}</p>`).join("")}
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
