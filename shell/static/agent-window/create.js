// The window 建立 agent (docs/design/make-agent.md, section 7.6).
WINDOWS.create = {
  heading: () => "建立 agent",
  go: "建立",
  working: "正在建立…",
  cannot: "現在不能建立 agent",
  showsForm: true,

  prepare(plan, before){
    if (plan.space_id === null && !plan.spaces.length) return "你的帳號還沒有可以用的 Space。請問老師。";
    if (!form) form = makeForm({spaces: plan.space_id === null ? plan.spaces : [], start: plan.fields || {}, typed: before,
                               myTool: plan.my_tool, onType: () => form.onType()});
  },

  open(failure){
    const wrong = form.show((failure && failure.fields) || {});
    const go = button(failure && failure.retry ? "再試一次" : "建立", () => this.press(), "main");
    const hint = () => {
      go.disabled = !form.hasName();
      return go.disabled ? "先寫名字，才能建立。" : "按建立就會在 Agent Builder 做一個新的。";
    };
    form.onType = () => { document.getElementById("hint").textContent = hint(); };
    show(this.heading(), [form.element, ...(failure ? [failedBox(failure)] : [])], [button("取消", askClose), go],
         {hint: hint(), focus: wrong || (failure ? go : form.first)});
  },

  press(){
    if (document.getElementById("space") && form.space() === null){
      form.show({space: "請選一個 Space。"}).focus();
      return;
    }
    name = form.fields().name.trim();
    send({choice: "make", fields: form.fields(), space_id: form.space()});
  },

  sameAs: () => true,   // nothing of a new agent can change while the window is open

  done(result){
    const close = button("關閉", () => leave());
    show(`「${name}」建好了${nowAsk(result)}`, [...(result.notes || []).map(note => el("p", {}, note)), ...details(result.details)],
         [close, button("和它聊", () => leave("chat"), "main")],
         {hint: MOCK ? "模擬完成，沒有真的建立。" : "請把 agents/ 和 agents.json 一起 commit。", focus: close});
  },
};
