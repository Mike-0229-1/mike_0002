// The fields of the 確認視窗: Space, 名字, 用途, 個性, 工具. The backend checks them (shell/agent_window.py).

// makeForm(spaces, typed, onType): spaces is empty when the project already has a Space. typed: the words before F5.
function makeForm(spaces, typed, onType){
  const boxes = {}, notes = {}, saved = typed.fields || {};

  function field(key, label, box){
    box.id = key;
    box.setAttribute("aria-describedby", `${key}-wrong`);
    box.oninput = () => { problem(key, ""); onType(); };
    boxes[key] = box;
    notes[key] = el("p", {class: "wrong", id: `${key}-wrong`, "aria-live": "polite"});
    return [el("label", {class: "fld"}, label, box), notes[key]];
  }

  function problem(key, text){
    notes[key].textContent = text;
    if (boxes[key]) boxes[key].setAttribute("aria-invalid", String(!!text));
  }

  function spaceField(){
    if (!spaces.length) return [];
    if (spaces.length === 1) return [el("p", {}, `Space：${spaces[0].name}（${spaces[0].id}）`)];
    const box = el("select", {}, el("option", {value: ""}, "請選一個"),
      ...spaces.map(space => el("option", {value: space.id}, `${space.name}（${space.id}）`)));
    box.value = typed.space_id ?? "";
    return field("space", "Space", box);
  }

  function tool(name, about, chosen){
    const attributes = {type: "radio", name: "tools", value: name};
    return el("label", {class: chosen ? "tool" : "tool off"},
      el("input", chosen ? {...attributes, checked: ""} : {...attributes, disabled: ""}),
      el("span", {}, name, el("small", {}, about)));
  }

  const name = el("input", {type: "text", placeholder: "例：海盜店長", autocomplete: "off"});
  const purpose = el("textarea", {rows: 1, placeholder: "例：用海盜的口氣和客人聊天"});
  const personality = el("textarea", {rows: 4,
    placeholder: "例：你是一位海盜，開了一間小點心店。說話要像海盜，但是要有禮貌。"});
  purpose.onkeydown = event => { if (event.key === "Enter" && !event.isComposing) event.preventDefault(); };   // one line
  notes.tools = el("p", {class: "wrong", "aria-live": "polite"});
  const element = el("div", {class: "form"}, ...spaceField(), ...field("name", "名字", name),
    ...field("purpose", "用途", purpose), ...field("personality", "個性", personality),
    el("fieldset", {}, el("legend", {}, "工具"),
      tool("我的工具", "只用你自己做的工具。", true),
      tool("vans-mcp 全部", "這個還沒做好，現在不能選。", false)),
    notes.tools);
  for (const key of ["name", "purpose", "personality"]) boxes[key].value = saved[key] || "";
  name.addEventListener("input", () => problem("name", name.value.trim() ? "" : "還沒有寫名字。"));

  return {
    element,
    first: name,
    hasName: () => !!name.value.trim(),
    hasWords: () => [name, purpose, personality].some(box => box.value.trim()),
    fields: () => ({name: name.value, purpose: purpose.value.replace(/\s*\n\s*/g, " "),   // a paste can have more lines
                    personality: personality.value, tools: "我的工具"}),
    space: () => spaces.length === 1 ? spaces[0].id : boxes.space && boxes.space.value ? Number(boxes.space.value) : null,
    // The radios stay as they are: only 我的工具 can be chosen, and a disabled one does not show that it is chosen.
    lock(on){ for (const box of element.querySelectorAll("input[type=text], textarea, select")) box.disabled = on; },
    // Show the text under each wrong field, and give the first of them.
    show(problems){
      for (const key of Object.keys(notes)) problem(key, problems[key] || "");
      return ["space", "name", "purpose", "personality"].filter(key => problems[key]).map(key => boxes[key])[0];
    },
  };
}
