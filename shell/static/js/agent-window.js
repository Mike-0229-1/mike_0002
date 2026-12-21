// The 確認視窗 on top of VCStage (docs/adr/0010, docs/design/make-agent.md, section 4.4): a frame of its own port.
// The window makes and changes the agent. This file only opens and closes it, and shows the result in the list and in
// the chat.

let AGENT_WINDOW = null;             // the open frame; null = closed
const WINDOW_OPEN = "agent-window";  // in sessionStorage: the address of the open window, for F5

let WINDOW_OPENER = "";              // the id of the button that opened it, for the focus after it closes

const makeAgent = () => openAgentWindow("create");   // ＋ 建立 agent

// what: the "do" of a button from the backend (project_agents_list.BUTTONS). The backend decides what the window shows.
// more: {name, agent_id, want} for connect, and the name for create (agent_work.Asked). page: 1 from a hint (page-hint.js).
// Read the address first: after a restart of VCStage the window has another port.
async function openAgentWindow(what, file, more = {}){
  WINDOW_OPENER = document.activeElement?.id || "";
  const r = await getJSON("/api/project-agents");
  if (AGENT_WINDOW) return;
  if (r.ok && r.data.window.url) return showAgentWindow(`${r.data.window.url}#do=${encodeURIComponent(what)}${
    file ? "&file=" + encodeURIComponent(file) : ""}${
    Object.entries(more).filter(([, value]) => value !== null && value !== undefined).map(([key, value]) => `&${key}=${encodeURIComponent(value)}`).join("")}${STATUS && STATUS.mock ? "&mock=1" : ""}`);
  if (r.ok) SET.window = r.data.window;
  else SET.projectNote = r.data.error || "打不開視窗。請再試一次。";
  renderProjectAgents();
}

function showAgentWindow(url){
  rememberRows();
  const frame = document.createElement("iframe");
  Object.assign(frame, {id: "agent-window", title: "agent 的視窗", src: url});
  frame.onload = () => frame.focus();   // the window chooses the field
  for (const one of document.body.children) one.inert = true;   // nothing behind the window works
  document.body.append(frame);
  AGENT_WINDOW = frame;
  sessionStorage.setItem(WINDOW_OPEN, url);
}

function closeAgentWindow(){
  AGENT_WINDOW.remove();
  AGENT_WINDOW = null;
  sessionStorage.removeItem(WINDOW_OPEN);
  for (const one of document.body.children) one.inert = false;
  (document.getElementById(WINDOW_OPENER) || document.getElementById("make-agent"))?.focus();
  goToRow();   // the agent that the student just made
}

// F5 while the window is open: open it again. Not after a restart of VCStage: then the window knows nothing any more.
async function reopenAgentWindow(){
  const url = sessionStorage.getItem(WINDOW_OPEN);
  if (!url) return;
  const r = await getJSON("/api/project-agents");
  if (r.ok && r.data.window.url && url.startsWith(r.data.window.url)) showAgentWindow(url);
  else sessionStorage.removeItem(WINDOW_OPEN);
}

// An answer came: the list, and the first 聊天對象 can be new.
async function agentsChanged(){
  WORK_DONE = true;
  loadPageHint(true);
  readGoneAgain();
  await syncAgent();
  if (SETTINGS_OPEN) await refreshSettings();
}

// 和它聊 in the window. Nothing else changes who the chat talks to.
// During a reply it waits, and says so: nobody can take over in the middle of a reply.
async function chatWithMadeAgent(){
  const r = await getJSON("/api/project-agents"), made = r.ok && r.data.window.made;
  if (!made) return showPartnerNote(r.data.error || "換不了人。請再試一次。");
  NEXT_PARTNER = made.name;
  renderWhoBar(); syncTalkButtons();
  while (busy()) await new Promise(done => setTimeout(done, 50));   // a reply, or the 對話清單 is on its way
  NEXT_PARTNER = "";
  await talkTo(made);
}

window.addEventListener("message", event => {
  if (!AGENT_WINDOW || event.source !== AGENT_WINDOW.contentWindow
      || event.origin !== new URL(AGENT_WINDOW.src).origin) return;
  if (event.data === "agent-window:done") agentsChanged();
  if (event.data === "agent-window:close") closeAgentWindow();
  if (event.data === "agent-window:chat"){ closeAgentWindow(); chatWithMadeAgent(); }
});
