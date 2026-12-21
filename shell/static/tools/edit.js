// 修改程式: the editor in the right column, the check of the text, and the save (docs/design/my-tools-page.md, section 4).
// Only one tool is in the editor at a time. EDIT holds the elements of the editor, and page.js never draws them again
// while it is open. So the text, the caret and the undo steps stay when a file changes.

const CHECK_AFTER_MS = 500;

// {name, version: the one the student started from, box: the text box, base: its first text, saving, wrong,
//  problem: why the last save failed, unsure: a save got no answer, so VCStage can have saved it,
//  gone: the file is not there any more, seeNew: show the new program}
let EDIT = null;
let CHECK_TIMER = 0;

const hasUnsaved = () => !!EDIT && EDIT.box.value !== EDIT.base;

function startEdit(tool){
  const box = el("textarea", {class: "edit-box", wrap: "off", spellcheck: "false", autocomplete: "off",
    autocapitalize: "off", "aria-label": `${tool.file} 的程式`, "aria-describedby": "edit-keys edit-say",
    oninput: onType, onkeydown: onKey, onblur: () => { LEAVE_BOX = false; }});
  box.addEventListener("compositionend", checkSoon);
  box.value = tool.text;   // the browser makes each newline a \n; the save puts the old ones back
  DONE = {version: "", say: ""};
  EDIT = {name: tool.tool_name, version: tool.version, box, base: box.value,
          saving: false, wrong: null, problem: "", unsure: false, gone: false, seeNew: false};
  document.getElementById("code-side").replaceChildren(
    el("h2", {}, "Python 函式"),
    el("p", {class: "file"}, tool.file),
    el("div", {class: "edit-bar"},
      el("div", {class: "edit-row"},
        el("button", {class: "save small", id: "edit-save", type: "button", onclick: saveEdit}, "存檔"),
        el("button", {class: "save ghost small", id: "edit-drop", type: "button", onclick: dropEdit}, "不存"),
        el("span", {class: "kind", id: "edit-keys"}, "Tab 會加四個空格。先按 Esc 再按 Tab，就離開編輯框。")),
      el("div", {id: "edit-say", role: "status"})),
    el("div", {class: "editor"}, el("div", {class: "edit-lines", "aria-hidden": "true"}), box),
    el("div", {id: "edit-new"}));
  updateEdit();
  box.focus();
  box.setSelectionRange(0, 0);
  checkEdit();   // a broken tool shows its line at once
}

// Close the editor and show the saved program. The text in it is gone.
function endEdit(){
  clearTimeout(CHECK_TIMER);
  EDIT = null;
  SHOWN = "";
  blockTry("");
  showLeave(null);
}

function dropEdit(){
  endEdit();
  show();
  document.getElementById("edit")?.focus();
}

// ---- the keyboard

let LEAVE_BOX = false;   // after Esc, the next Tab leaves the text box

function onKey(event){
  if (event.isComposing) return;   // the key belongs to the window where the student picks a Chinese character
  const plain = !event.shiftKey && !event.ctrlKey && !event.altKey && !event.metaKey;
  if (event.key === "Tab" && plain && !LEAVE_BOX && !EDIT.saving){
    event.preventDefault();
    // execCommand keeps the undo steps; not each browser has it for a text box
    if (!document.execCommand("insertText", false, "    ")){
      const box = event.target;
      box.setRangeText("    ", box.selectionStart, box.selectionEnd, "end");
      onType(event);
    }
  }
  LEAVE_BOX = event.key === "Escape";
}

function onType(event){
  EDIT.problem = "";
  forgetOutcome(EDIT.name);
  updateEdit();
  if (!event.isComposing) checkSoon();
}

// ---- the check

function checkSoon(){
  clearTimeout(CHECK_TIMER);
  CHECK_TIMER = setTimeout(checkEdit, CHECK_AFTER_MS);
}

async function checkEdit(){
  const edit = EDIT;
  if (!edit || edit.saving) return;
  const text = edit.box.value;
  const r = await postJSON("/api/tools/check", {tool_name: edit.name, text});
  if (EDIT !== edit || edit.box.value !== text || edit.saving) return;   // a newer check comes
  if (r.ok) edit.wrong = wrongOf(r.data);
  updateEdit();
}

// {line, text} of an answer that says the text is not good. A text that is too long has no line.
function wrongOf(answer){
  if (answer.error === "tool_broken") return {line: answer.line, text: answer.message};
  return answer.error === "too_long" ? {line: null, text: answer.message} : null;
}

// ---- the save

async function saveEdit(){
  const edit = EDIT;
  if (edit.saving || !hasUnsaved()) return;
  clearTimeout(CHECK_TIMER);
  edit.saving = true;
  edit.problem = "";
  updateEdit();
  const r = await postJSON("/api/tools/save", {tool_name: edit.name, text: edit.box.value, version: edit.version});
  edit.saving = false;
  if (r.ok && r.data.ok){
    DONE = {version: r.data.tool.version, say: "存好了。試用和 agent 會用新的程式。"};
    endEdit();
    replaceTool(r.data.tool);
    document.getElementById("edit")?.focus();
    return;
  }
  edit.wrong = wrongOf(r.data);
  const noAnswer = r.status === 0 || (r.ok && r.data.ok === undefined);   // or nobody can read the answer
  if (noAnswer) edit.unsure = true;   // it stays: a later change of the file can be this save
  if (!edit.wrong) edit.problem = noAnswer
    ? "沒有收到 VCStage 的回答，不知道有沒有存檔。先複製你的文字，再重新整理網頁，看看程式。如果沒有存到，再貼上並存檔。"
    : r.data.message || r.data.error || `沒有存檔：VCStage 回覆了錯誤（HTTP ${r.status}）。`;
  updateEdit();
  edit.box.focus();
  if (r.data.error === "file_changed") await refresh();   // it shows the new program and the two choices
}

// ---- show the state. It never changes the text of the student

function updateEdit(){
  if (!EDIT) return;
  const {box, wrong, problem, saving} = EDIT, unsaved = hasUnsaved();
  const now = EDIT.gone ? null : chosenTool();
  // no version: nobody can read the file at this moment, so it is not known if it changed
  const changed = !!now && now.version !== null && now.version !== EDIT.version;
  blockTryOnce(unsaved ? "先存檔，再試用" : "");
  box.readOnly = saving;
  const save = document.getElementById("edit-save");
  save.disabled = saving || !unsaved;
  save.textContent = saving ? "存檔中…" : "存檔";
  document.getElementById("edit-drop").disabled = saving;
  box.setAttribute("aria-invalid", !!wrong);
  drawNumbers(wrong && wrong.line);
  sayInEdit(wrong ? wrong.text : "", EDIT.gone ? "這個檔案已經不在 tools/ 裡，所以不能存檔。" :
    changed && EDIT.unsure ? "這個檔案已經和你開始改的時候不同，可能是你剛剛存的，所以不能再存檔。先看新的程式，和你的文字比一比。" :
    changed ? "Coding Agent 或別的程式剛剛改了這個檔案，所以不能存檔。" : problem, changed);
  showNew(changed && EDIT.seeNew ? now : null);
}

function blockTryOnce(reason){
  if (TRY_BLOCKED !== reason) blockTry(reason);
}

// The two texts above the editor. It draws only a change: a screen reader reads each one, and a button keeps the focus.
function sayInEdit(wrong, problem, changed){
  const say = document.getElementById("edit-say"), key = JSON.stringify([wrong, problem, changed, EDIT.seeNew]);
  if (say.dataset.key === key) return;
  const focused = document.activeElement?.id;
  say.dataset.key = key;
  say.replaceChildren(
    ...(wrong ? [el("p", {class: "say wrong"}, wrong)] : []),
    ...(problem ? [el("div", {class: "note"},
      el("p", {}, problem),
      ...(changed ? [el("p", {}, "要用新的程式繼續改：先複製你的文字，再按「不存」。")] : []),
      el("div", {class: "edit-row"},
        ...(changed ? [el("button", {class: "save ghost small", id: "edit-see", type: "button", onclick: () => {
          EDIT.seeNew = !EDIT.seeNew;
          updateEdit();
          if (EDIT.seeNew) scrollToNew();
        }}, EDIT.seeNew ? "收起新的程式" : "看新的程式")] : []),
        copyButton("複製我的文字", () => EDIT.box.value)))] : []));
  if (focused === "edit-see") document.getElementById("edit-see")?.focus();
}

// The new program of the other program, under the editor.
function showNew(tool){
  const place = document.getElementById("edit-new"), version = tool ? tool.version : "";
  if ((place.dataset.version || "") === version) return;
  place.dataset.version = version;
  place.replaceChildren(...(!tool ? [] : [el("h2", {}, "新的程式"),
    tool.text === null ? el("p", {class: "note"}, `不能顯示程式：${tool.reason}`)
                       : codeLines(tool.text, tool.usable ? null : tool.line, [])]));
}

// The new program is below a long editor: without this, the student sees no change after 「看新的程式」.
function scrollToNew(){
  const place = document.getElementById("edit-new");
  place.style.scrollMarginTop = `${document.querySelector(".edit-bar").offsetHeight}px`;   // the bar stays on top of it
  place.scrollIntoView();
}

// The line numbers next to the text box. The box is as high as its text, so the two always scroll together.
function drawNumbers(wrongLine){
  const numbers = document.querySelector("#code-side .edit-lines"), count = EDIT.box.value.split("\n").length;
  if (numbers.children.length !== count){
    numbers.replaceChildren(...Array.from({length: count}, (_, i) => el("div", {}, String(i + 1))));
    EDIT.box.rows = count + 1;   // one more: the scrollbar for long lines must not hide the last line
  }
  numbers.querySelector(".bad")?.classList.remove("bad");
  if (wrongLine) numbers.children[wrongLine - 1]?.classList.add("bad");
}

// ---- before the student leaves the text

// Ask on the page before another tool takes the place of the text. next: that tool, or null to hide the question.
function showLeave(next){
  const box = document.getElementById("leave");
  box.hidden = !next;
  box.replaceChildren(...(!next ? [] : [
    el("p", {}, "你的修改還沒存檔。換工具以後，沒存的字會不見。"),
    el("div", {class: "edit-row"},
      el("button", {class: "save small", id: "leave-stay", type: "button", onclick: () => {
        showLeave(null);
        EDIT.box.focus();
      }}, "繼續修改"),
      el("button", {class: "save ghost small", type: "button", onclick: () => {
        endEdit();
        choose(next.tool_name);
      }}, `不存，換到「${next.title}」`))]));
  if (next) document.getElementById("leave-stay").focus();
}

// The browser asks before the page closes, loads again, or gets a new address after a restart of VCStage.
window.addEventListener("beforeunload", event => {
  if (!hasUnsaved()) return;
  event.preventDefault();
  event.returnValue = true;   // for older browsers
});
