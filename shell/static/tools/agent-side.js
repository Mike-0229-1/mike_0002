// The left column 「agent 看到的」: the names, the purpose and the values of one tool. The 試用 in it is in try.js.

const TYPE_TEXT = {text: "文字", integer: "整數", decimal: "小數", yes_no: "是／否"};

function showAgentSide(tool){
  const side = document.getElementById("agent-side");
  const focused = side.contains(document.activeElement) ? document.activeElement : null;
  const {id, selectionStart, selectionEnd} = focused || {};
  side.replaceChildren(
    el("h2", {}, "agent 看到的"),
    ...(tool.usable ? [] : [brokenNote(tool)]),
    el("dl", {},
      item("title", "中文名稱", tool.title),
      item("tool_name", "英文名字", el("code", {}, tool.tool_name)),
      // a broken tool can have no purpose and no values only because its program is not readable
      ...(tool.usable || tool.purpose ? [item("purpose", "用途", tool.purpose || "（沒有寫用途）")] : []),
      ...(tool.usable ? [
        el("div", {}, el("dt", {}, "要填的值"), el("dd", {}, valueList(tool))),
        tryPart(tool),
        item("result", "結果", el("div", {id: "try-result"}, resultText(tool))),
      ] : [])));
  const again = id && document.getElementById(id);
  if (!again) return;
  again.focus();   // the student was typing here when the file changed
  if (selectionStart != null && again.setSelectionRange) again.setSelectionRange(selectionStart, selectionEnd);
}

// One thing with places in the program: places.js lights them up together. tabindex: also for the keyboard.
const item = (key, name, content) =>
  el("div", {"data-item": key, tabindex: "0"}, el("dt", {}, name), el("dd", {}, content));

function valueList(tool){
  if (!tool.values.length) return "這個工具不用填值。";
  // no tabindex: the keyboard stops at the input box in it
  return el("ul", {class: "values"}, ...tool.values.map(value => el("li", {"data-item": `value:${value.name}`},
    el("label", {class: "label", for: `value-${value.name}`}, value.label), " ",
    ...(value.label === value.name ? [] : [el("code", {}, value.name), " "]),
    el("span", {class: "kind", id: `about-${value.name}`}, `${TYPE_TEXT[value.type]}，${defaultText(value)}`),
    valueInput(tool, value))));
}

function brokenNote(tool){
  const where = `${tool.file} 第 ${tool.line} 行：${tool.reason}`;
  return el("div", {class: "note broken"},
    el("p", {}, el("strong", {}, "這個工具不能用。")),
    el("p", {}, where),
    copyButton("複製給 Coding Agent", `我的工具不能用，請幫我修好。${where}`));
}
