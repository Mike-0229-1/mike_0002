// The left column 「agent 看到的」: the names, the purpose and the values of one tool.

const TYPE_TEXT = {text: "文字", integer: "整數", decimal: "小數", yes_no: "是／否"};

function showAgentSide(tool){
  document.getElementById("agent-side").replaceChildren(
    el("h2", {}, "agent 看到的"),
    ...(tool.usable ? [] : [brokenNote(tool)]),
    el("dl", {},
      ...item("中文名稱", tool.title),
      ...item("英文名字", el("code", {}, tool.tool_name)),
      // a broken tool can have no purpose and no values only because its program is not readable
      ...(tool.usable || tool.purpose ? item("用途", tool.purpose || "（沒有寫用途）") : []),
      ...(tool.usable ? item("要填的值", valueList(tool.values)) : [])));
}

const item = (name, content) => [el("dt", {}, name), el("dd", {}, content)];

function valueList(values){
  if (!values.length) return "這個工具不用填值。";
  return el("ul", {class: "values"}, ...values.map(value => el("li", {},
    el("span", {class: "label"}, value.label), " ",
    ...(value.label === value.name ? [] : [el("code", {}, value.name), " "]),
    el("span", {class: "kind"}, `${TYPE_TEXT[value.type]}，${value.required ? "一定要填" : "可以不填"}`))));
}

function brokenNote(tool){
  const where = `${tool.file} 第 ${tool.line} 行：${tool.reason}`;
  return el("div", {class: "note broken"},
    el("p", {}, el("strong", {}, "這個工具不能用。")),
    el("p", {}, where),
    copyButton("複製給 Coding Agent", `我的工具不能用，請幫我修好。${where}`));
}
