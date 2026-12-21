// 試用: the input boxes, the run, and the marks next to the program (docs/design/my-tools-page.md, section 3).
// The columns are drawn again when the file changes, so all that must stay is in TRIES and not in the page.
//
// For the editor of the program:
//   blockTry("先存檔，再試用")  the button is off and shows this reason; blockTry("") turns it on again
//   forgetOutcome(tool_name)   the result and the marks of the last run go away; the typed values stay
//   updateTry()               draws the marks again after the lines of the program were drawn again

const TRY_WARNING = "會真的執行，也會真的改資料。";
const MARK_CHARS = 200;   // a mark is short; the left column has the whole result
const NUMBER_RULES = {
  integer: {pattern: /^[+-]?\d+$/, is: Number.isSafeInteger, say: "要填整數，例如 3"},
  decimal: {pattern: /^[+-]?(\d+\.?\d*|\.\d+)$/, is: Number.isFinite, say: "要填數字，例如 1.5"},
};

const TRIES = {};      // tool_name -> {typed: {name: text}, outcome}. outcome: {text, marks, bad, answer or say}
let RUNNING = null;    // tool_name of the tool that runs now
let TRY_BLOCKED = "";  // why a 試用 is not possible now

const tryOf = name => Object.hasOwn(TRIES, name) ? TRIES[name] : (TRIES[name] = {typed: Object.create(null), outcome: null});

function blockTry(reason){
  TRY_BLOCKED = reason;
  updateTry();
}

function forgetOutcome(name){
  tryOf(name).outcome = null;
  updateTry();
}

// ---- the left column

// The input box of one value. An empty box means: not filled in.
function valueInput(tool, value){
  const typed = tryOf(tool.tool_name).typed;
  const change = event => {
    typed[value.name] = event.target.value;
    if (RUNNING !== tool.tool_name) forgetOutcome(tool.tool_name);
  };
  const attributes = {id: `value-${value.name}`, "data-value": value.name, oninput: change,
                      "aria-describedby": `about-${value.name} try-say`};
  if (value.type === "yes_no"){
    const box = el("select", attributes, el("option", {value: ""}, value.required ? "請選擇" : "不填"),
      el("option", {value: "true"}, "是"), el("option", {value: "false"}, "否"));
    box.value = typed[value.name] || "";
    if (box.selectedIndex < 0) box.value = "";   // the type of the value changed after the student typed
    return box;
  }
  const keyboard = {integer: {inputmode: "numeric"}, decimal: {inputmode: "decimal"}}[value.type] || {};
  const box = el("input", {type: "text", autocomplete: "off", ...keyboard, ...attributes});
  box.value = typed[value.name] || "";
  return box;
}

// "可以不填，不填就用 1"
function defaultText(value){
  if (value.required) return "一定要填";
  const text = value.type === "yes_no" ? {True: "是", False: "否"}[value.default] || value.default : value.default;
  return `可以不填，不填就用 ${text}`;
}

function tryPart(tool){
  return el("div", {class: "try"},
    el("div", {class: "row"},
      el("button", {class: "save", id: "try", type: "button", "aria-describedby": "try-warning try-blocked",
                    onclick: () => tryTool(tool.tool_name)}, "試用"),
      el("span", {class: "kind", id: "try-warning"}, TRY_WARNING)),
    el("p", {class: "kind", id: "try-blocked"}),
    el("p", {id: "try-say", role: "status"}));
}

const resultText = tool => tool.places.result.length ? "函式用 return 回答的話" : "這個函式沒有用 return 回答";

// ---- the run

// {values} for the request, or {bad: [names], say} when a number is wrong. The server checks all other things.
function readValues(tool){
  const typed = tryOf(tool.tool_name).typed, values = Object.create(null), wrong = [];
  for (const value of tool.values){
    const text = typed[value.name] || "", rule = NUMBER_RULES[value.type];
    if (!text.trim()) continue;
    if (value.type === "yes_no"){
      if (["true", "false"].includes(text)) values[value.name] = text === "true";
    }
    else if (!rule) values[value.name] = text;
    else if (!rule.pattern.test(text.trim())) wrong.push([value, rule.say]);
    else if (!rule.is(Number(text))) wrong.push([value, "的數字太大了"]);
    else values[value.name] = Number(text);
  }
  if (!wrong.length) return {values};
  return {bad: wrong.map(([value]) => value.name),
          say: `還沒有執行：${wrong.map(([value, say]) => `「${value.label}」${say}`).join("；")}。`};
}

async function tryTool(name){
  const tool = chosenTool();
  if (RUNNING || TRY_BLOCKED || !tool || tool.tool_name !== name) return;
  const mine = tryOf(name), read = readValues(tool);
  if (read.say){
    mine.outcome = {text: tool.text, bad: read.bad, say: read.say};
    updateTry();
    return focusBad();
  }
  RUNNING = name;
  mine.outcome = null;
  updateTry();
  const r = await postJSON("/api/tools/try", {tool_name: name, values: read.values});
  await refresh();   // the file can have changed: then the lines of the answer can be wrong for the program on the screen
  RUNNING = null;
  const now = TOOLS.find(found => found.tool_name === name);
  if (now) mine.outcome = outcomeOf(r, now, now.text === tool.text && !TRY_BLOCKED);
  updateTry();
  if (CHOSEN !== name || document.activeElement !== document.body) return;
  if (mine.outcome && mine.outcome.bad) focusBad();
  else document.getElementById("try")?.focus();   // the button lost the focus when it was off
}

function outcomeOf(r, tool, marks){
  const answer = r.data, base = {text: tool.text, marks};
  if (!r.ok) return {...base, say: answer.message || answer.error || `VCStage 回覆了錯誤（HTTP ${r.status}）。`};
  if (answer.ok) return {...base, answer, say: "做完了。"};
  // the message of the answer is for an agent; the student gets the same facts in other words
  if (answer.error === "missing_values")
    return {...base, bad: answer.missing.map(value => value.name),
            say: `還沒有執行：還沒填${answer.missing.map(value => `「${value.label}」`).join("、")}。`};
  if (answer.error === "timed_out")
    return {...base, say: "超過 30 秒還沒做完，所以已經停止。它可能已經做了一部分，請先檢查資料。"};
  if (answer.error === "tool_failed")
    return {...base, answer, say: `執行時出錯。${answer.file} 第 ${answer.line} 行：${answer.reason}\n它可能已經做了一部分，請先檢查資料。`};
  if (answer.error === "tool_broken")
    return {...base, say: `還沒有執行：${answer.file} 第 ${answer.line} 行：${answer.reason}`};
  return {...base, say: `還沒有執行：${answer.message}`};
}

const focusBad = () => document.querySelector("#agent-side [aria-invalid=true]")?.focus();

// ---- show the state. It changes only small parts, so it can run at any time

function updateTry(){
  const tool = TOOLS && chosenTool();
  clearMarks();
  if (!tool || !tool.usable) return;
  const mine = tryOf(tool.tool_name);
  if (mine.outcome && mine.outcome.text !== tool.text) mine.outcome = null;   // the program is another one now
  const outcome = mine.outcome || {}, runs = RUNNING === tool.tool_name;
  const button = document.getElementById("try");
  if (!button) return;   // this tool is not drawn yet
  button.disabled = !!(RUNNING || TRY_BLOCKED);
  button.textContent = runs ? "執行中…" : "試用";
  const reason = TRY_BLOCKED || (RUNNING && !runs ? "另一個工具還在執行，等它做完再試用。" : "");
  document.getElementById("try-blocked").textContent = reason;
  document.getElementById("try-blocked").hidden = !reason;
  const say = document.getElementById("try-say");
  if (say.textContent !== (outcome.say || "")) say.textContent = outcome.say || "";
  say.className = !outcome.say ? "" : outcome.answer?.ok ? "say good" : "say wrong";
  for (const box of document.querySelectorAll("#agent-side [data-value]")){
    box.disabled = runs;   // the marks must belong to the values in the boxes
    box.setAttribute("aria-invalid", !!outcome.bad?.includes(box.dataset.value));
  }
  const answer = outcome.answer?.ok ? outcome.answer : null;
  document.getElementById("try-result").textContent = !answer ? resultText(tool)
    : answer.result === null ? "None（沒有回傳值）"
    : typeof answer.result === "string" ? answer.result : answer.result_text;
  if (outcome.marks && outcome.answer) drawMarks(tool, outcome.answer);
}

// ---- the marks in the right column

function drawMarks(tool, answer){
  if (!answer.ok){
    if (answer.file === tool.file) addMark(answer.line, answer.reason, "error");   // else the line is in a shared file
    return;
  }
  for (const [name, text] of Object.entries(answer.values_text))
    addMark(tool.places.values[name].parameter.line, `${name} = ${text}`, "value");
  if (answer.return_line !== null) addMark(answer.return_line, `回傳 ${answer.result_text}`, "value");
}

function addMark(number, text, kind){
  const line = document.querySelector(`#code-side .line[data-line="${number}"]`);
  if (!line) return;
  // a row of its own under the line: next to a long line, the student would have to scroll to see it
  let row = line.nextElementSibling;
  if (!row || !row.classList.contains("marks")) line.after(row = el("div", {class: "marks"}));
  const letters = [...text.replace(/\s+/g, " ")];
  row.append(el("span", {class: `mark ${kind}`},
    letters.length > MARK_CHARS ? letters.slice(0, MARK_CHARS).join("") + "…" : letters.join("")));
  if (kind === "error") line.classList.add("bad");
}

function clearMarks(){
  for (const row of document.querySelectorAll("#code-side .marks")){
    row.previousElementSibling.classList.remove("bad");   // only a usable tool has marks, so no other red line is there
    row.remove();
  }
}
