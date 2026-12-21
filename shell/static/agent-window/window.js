// The 確認視窗. The address says what to do and to which agent: #do=create, or #do=send&file=agent_k3f9.
// In 模擬模式 it also has &mock=1: the window then says that nothing is real.
// Each text of the platform or of a file is only text: use el() of tools/dom.js, never innerHTML.

const WIN = document.getElementById("win");
const asked = new URLSearchParams(location.hash.slice(1));
const DO = asked.get("do") || "", FILE = asked.get("file");
const MOCK = asked.has("mock");
const KEEP = "agent-window";   // what the student sent, for F5. It goes away when the window closes
const LOST = "lost";           // the code when VCStage itself did not answer

let form = null;      // from makeForm(); null for 繼續
let file = FILE;      // the Agent 設定 of this work, when it is written
let name = "";
let working = false;
let shown = null;     // the arguments of the last show(), to come back from the question
let asking = false;
let lost = false;     // VCStage did not answer, so the work can still run
let request = null;   // the name of what the window sent last, to find its answer again

// The only thing that the window tells VCStage. word: done, close or chat.
function tell(word){ parent.postMessage(`agent-window:${word}`, "*"); }

function leave(word = "close"){
  sessionStorage.removeItem(KEEP);
  tell(word);
}

function button(label, onclick, main = false){
  return el("button", {class: main ? "save" : "save ghost", type: "button", onclick}, label);
}

// parts and buttons are elements. focus: the element that gets the focus.
function show(title, parts, buttons, {hint = "", focus = null, role = "dialog"} = {}){
  if (role === "dialog") shown = [title, parts, buttons, {hint, focus}];
  WIN.setAttribute("role", role);
  WIN.classList.toggle("wide", !!form && parts.includes(form.element));
  const tiny = el("p", {id: "hint", role: "status"}, hint);
  const mock = MOCK ? [el("p", {class: "mock"}, "模擬模式：不會真的建立，也不會改檔案。")] : [];
  WIN.replaceChildren(el("h1", {id: "title"}, title), ...mock, ...parts, el("div", {class: "foot"}, tiny, ...buttons));
  (focus || WIN).focus();
}

const main = text => el("p", {class: "main"}, text);
const title = () => DO === "send" ? `要繼續做完「${name}」嗎？` : "建立 agent";

// ---------- close
function askClose(){
  if (working) return;   // the work goes on, and the student sees how it ends
  if (asking) return goBack();
  if (!form || file || !form.hasWords()) return leave();
  asking = true;
  const back = button("回去繼續改", goBack);
  show("你改的還沒有儲存。要關掉嗎？", [], [back, button("不要了", () => leave())], {focus: back, role: "alertdialog"});
}

function goBack(){
  asking = false;
  show(...shown);
}

// ---------- 建立 and 繼續
function showForm(failure = null){
  const wrong = form.show((failure && failure.fields) || {});
  const go = button(failure && failure.retry ? "再試一次" : "建立", sendForm, true);
  const hint = () => {
    go.disabled = !form.hasName();
    return go.disabled ? "先寫名字，才能建立。" : "按建立就會在 Agent Builder 做一個新的。";
  };
  form.onType = () => { document.getElementById("hint").textContent = hint(); };
  show(title(), [form.element, ...(failure ? [failedBox(failure)] : [])], [button("取消", askClose), go],
       {hint: hint(), focus: wrong || (failure ? go : form.first)});
}

function showResume(message){
  const cancel = button("取消", askClose);
  show(title(), [main(message)], [cancel, button("繼續", () => send({choice: "resume", file}), true)], {focus: cancel});
}

function sendForm(){
  if (document.getElementById("space") && form.space() === null){
    form.show({space: "請選一個 Space。"}).focus();
    return;
  }
  name = form.fields().name.trim();
  send({choice: "make", fields: form.fields(), space_id: form.space()});
}

async function send(body){
  if (lost){   // send it again only when VCStage did not get it
    const now = await lookFor(request);
    if (now.code === LOST) return finish(now);
    if (now.request) return follow(now);
  }
  request = Date.now().toString(36) + Math.random().toString(36).slice(2);
  sessionStorage.setItem(KEEP, JSON.stringify({do: DO, file: FILE, request, name, fields: body.fields || kept().fields,
                                               space_id: body.space_id ?? kept().space_id}));
  showWorking();
  finish(await ask("POST", "/window/answer", {...body, request}));
}

function kept(){
  const found = JSON.parse(sessionStorage.getItem(KEEP) || "{}");
  return found.do === DO && found.file === FILE ? found : {};
}

function showWorking(){
  working = true;
  if (form) form.lock(true);
  const buttons = [button("取消", askClose), button(DO === "send" ? "繼續" : "建立", () => {}, true)];
  for (const one of buttons) one.disabled = true;
  show(DO === "send" ? `正在做完「${name}」` : title(), form ? [form.element] : [], buttons, {hint: "正在建立…"});
}

const lookFor = name => ask("GET", "/window/work" + (name ? "?request=" + encodeURIComponent(name) : ""));

// After F5, or when VCStage did not answer: look until the work ends. now: what lookFor() gave.
// With now.request it is the work of this window. Without it, it is the work of another one.
async function follow(now){
  const mine = now.request ? request : null;
  if (!(mine && now.request.answer)){
    if (now.running && now.running.name) name = now.running.name;
    showWorking();
  }
  while (mine ? now.request && !now.request.answer : now.running){
    await new Promise(done => setTimeout(done, 1000));
    now = await lookFor(mine);
    if (now.code === LOST) return finish(now);
  }
  finish((mine ? now.request && now.request.answer : now.last) || noAnswer());
}

// ---------- the result
function finish(result){
  working = false;
  lost = result.code === LOST;
  if (form) form.lock(lost);   // 再試一次 must be for the same words
  if (result.name) name = result.name;
  if (result.file) file = result.file;
  if (!lost){
    sessionStorage.setItem(KEEP, JSON.stringify({...kept(), do: DO, file: FILE, name, result}));
    tell("done");   // the list in VCStage can be different now, also after a failure
  }
  if (result.ok) return showDone(result);
  if (form && !file) return showForm(result);
  showFailure(result, () => file ? send({choice: "resume", file}) : begin());
}

function showDone(result){
  const close = button("關閉", () => leave());
  show(`「${name}」建好了，現在可以找它。`, [...(result.notes || []).map(note => el("p", {}, note)), ...details(result.details)],
       [close, button("和它聊", () => leave("chat"), true)],
       {hint: MOCK ? "模擬完成，沒有真的建立。" : "請把 agents/ 和 agents.json 一起 commit。", focus: close});
}

// The Agent 設定 is written, or it was 繼續: the words cannot change here, and 再試一次 goes on with the same file.
function showFailure(result, retry){
  if (form) form.lock(true);
  const close = button("關閉", askClose);
  const again = button("再試一次", retry, true);
  show(name ? `「${name}」還沒有建立` : "現在不能建立 agent", [...(form ? [form.element] : []), failedBox(result)],
       result.retry ? [close, again] : [close], {focus: close});
}

function failedBox(result){
  return el("div", {class: "failed", role: "alert"}, el("p", {}, result.message || "VCStage 出錯了。請再按一次。"),
            ...details(result.details));
}

// 詳細內容, as detailsBox() of js/util.js. That one needs a script in the HTML, and the CSP of the window refuses it.
function details(given){
  if (!given) return [];
  const status = given.status ?? (given.error_type ? "" : "沒有回答");
  const lines = [["步驟", given.step], ["狀態碼", status], ["錯誤種類", given.error_type], ["平台的文字", given.platform_says]];
  return [el("details", {class: "platform-details"}, el("summary", {}, "詳細內容"),
    el("dl", {}, ...lines.filter(([, text]) => text).flatMap(([label, text]) => [el("dt", {}, label), el("dd", {}, String(text))])))];
}

// ---------- VCStage
function noAnswer(){
  return {ok: false, code: LOST, message: "VCStage 沒有回答。請確認終端機裡的程式還在執行，再按一次。", details: null, retry: true, file: null};
}

async function ask(method, path, body){
  const answer = await api(method, path, body);
  return answer.ok ? answer.data : answer.data.code ? answer.data : noAnswer();
}

async function begin(){
  const before = kept();
  name = before.name || "";
  show("建立 agent", [], [button("取消", askClose)], {hint: "請等一下…"});
  const plan = await ask("POST", "/window/plan", {do: DO, file: FILE});
  const spaces = plan.ok && DO === "create" && plan.space_id === null ? plan.spaces : [];
  const noSpace = plan.ok && DO === "create" && plan.space_id === null && !spaces.length;
  request = before.request || null;
  const now = before.result ? null : await lookFor(request);
  if (now && now.code === LOST) return showFailure(now, begin);
  if (plan.ok && DO === "create" && !noSpace && !form) form = makeForm(spaces, before, () => form.onType());
  if (plan.name) name = plan.name;
  if (before.result) return finish(before.result);   // F5: the student did not close the result yet
  if (now.request || now.running) return follow(now);   // F5 while it worked. Now it can be ready
  if (!plan.ok) return showFailure(plan, begin);
  if (DO === "send") return showResume(plan.message);
  if (noSpace) return showFailure({message: "你的帳號還沒有可以用的 Space。請問老師。", retry: true}, begin);
  showForm();
}

// ---------- the keyboard: Esc is 取消, and Tab stays in the window
document.addEventListener("keydown", event => {
  if (event.isComposing) return;
  if (event.key === "Escape"){
    event.preventDefault();
    askClose();
  }
  if (event.key !== "Tab") return;
  const stops = [...WIN.querySelectorAll("input, textarea, select, button, summary")].filter(one => !one.disabled);
  const at = document.activeElement, end = event.shiftKey ? stops[0] : stops.at(-1);
  if (stops.length && at !== end && WIN.contains(at) && at !== WIN) return;
  event.preventDefault();
  (event.shiftKey ? stops.at(-1) : stops[0] || WIN)?.focus();
});

begin();
