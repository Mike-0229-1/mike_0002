// 還原上一版: the row of buttons above the program, and the restore (docs/design/my-tools-page.md, section 5).
// The row is not there while the editor is open, so a restore never throws away text that is not saved.

let RESTORING = "";                    // tool_name of the tool that VCStage restores now
let DONE = {version: "", say: ""};     // what the last save or restore did: the row says so while the tool has this version

function programRow(tool){
  const busy = RESTORING === tool.tool_name, done = DONE.version === tool.version ? DONE.say : "";
  const edit = el("button", {class: "save ghost small", id: "edit", type: "button", onclick: () => startEdit(tool)}, "修改程式");
  const restore = el("button", {class: "save ghost small", id: "restore", type: "button",
    "aria-describedby": "restore-why", onclick: () => restoreTool(tool)}, busy ? "還原中…" : "還原上一版");
  edit.disabled = busy;   // the editor would open with a program that goes away
  edit.hidden = tool.text === null;
  restore.disabled = !!RESTORING || !!tool.no_restore;
  return el("div", {class: "edit-row", id: "program-row"}, edit, restore,
    el("span", {class: "kind", id: "restore-why"}, tool.no_restore || ""),
    el("span", {class: "kind", role: "status"}, done));
}

function updateProgramRow(){
  const tool = chosenTool();
  if (tool) document.getElementById("program-row")?.replaceWith(programRow(tool));   // no row while the editor is open
}

async function restoreTool(tool){
  if (RESTORING || EDIT) return;
  const name = tool.tool_name;
  RESTORING = name;
  DONE = {version: "", say: ""};
  updateProgramRow();
  const r = await postJSON("/api/tools/restore", {tool_name: name, version: tool.version});
  RESTORING = "";
  if (r.ok && r.data.ok){
    DONE = {version: r.data.tool.version, say: "還原好了。試用和 agent 會用這個程式。"};
    replaceTool(r.data.tool);
  }
  else {
    if (r.ok) await refresh();   // the file can have changed: then the row must be next to the new program
    const now = TOOLS.find(found => found.tool_name === name);
    const noAnswer = r.status === 0 || (r.ok && r.data.ok === undefined);   // or nobody can read the answer
    const say = noAnswer ? "VCStage 沒有回應，不知道有沒有還原。VCStage 重新開始以後，請重新整理網頁，再看程式。"
      : r.data.message || r.data.error || `沒有還原：VCStage 回覆了錯誤（HTTP ${r.status}）。`;
    if (now && now.no_restore !== say) DONE = {version: now.version, say};   // the row says no_restore already
  }
  updateProgramRow();
  if (EDIT || CHOSEN !== name || document.activeElement !== document.body) return;
  const button = document.getElementById("restore");   // it lost the focus when it was off
  (button && !button.disabled ? button : document.getElementById("edit"))?.focus();
}
