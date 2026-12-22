// ai.js：網頁朗讀、語音輸入和決策的唯一入口。
// 它把內容送到殼層的 /api/ai/ 下面，每一種功能有自己的網址。課堂金鑰由殼層處理，網頁裡沒有金鑰。
// 規則都在殼層（shell/ai.py 和 shell/ai_speak.py）。要改這個檔案，也要一起看那裡。
//
// 失敗時都丟出 Error：message 是可以直接給使用者看的中文說明，code 給程式判斷（例如 "busy"）。
//
// 每一種功能的規則：
//   - 只在使用者按了以後才呼叫。不可以在打開網頁時或用計時器自動呼叫，因為會用掉額度。
//   - 同一種一次一個。上一個還沒做完時，code 是 "busy"。
//   - 等待時讓按鈕不能按，並顯示「處理中…」。最多等 60 秒，超過時 code 是 "time_limit"。
//   - 失敗時不可以自動再試。顯示 message，讓使用者自己決定。
//   - 只有開這個專案的電腦可以用。別台電腦的 code 是 "not_this_computer"，網頁的其他部分要照常能用。
//
// 決策：對一段文字問一個問題，拿到固定形式的答案和把握。規則在 shell/ai_decide.py。
//   const { answer, confidence } = await ai.yesNo(留言, "這是在問問題嗎？");               // answer 是 true 或 false
//   const { answer, confidence } = await ai.choose(留言, "這是哪一種留言？", ["問題", "稱讚", "抱怨"]);
//   const { answer, confidence } = await ai.score(留言, "有多急？", ["不急", "有點急", "很急"]);   // 從最低排到最高
//   - choose 和 score 的 answer 是你寫的其中一個文字。
//   - confidence 是把握，從 0 到 1。太低時（例如小於 0.6），網頁要顯示「不確定」。
//   - 文字最多 4000 字。問題加上全部選項也最多 4000 字。
//   - 選項 2 到 255 個，等級 2 到 10 個，不可以空白或重複。
//   - AI 會判斷錯。結果只可以存進使用者剛新增的那一筆，不可以照結果自動刪除、隱藏或改其他資料。
//
// 朗讀：
//   const sound = await ai.speak("歡迎來到九份");   // 聲音開始播就回來
//   sound.stop();                                   // 中途停止
//   await sound.finished;                           // 等它播完，或等它被停止
//   await ai.speak("歡迎光臨！", { voice: "Puck", tone: "像海盜一樣大聲又開心" });   // 選聲音和語氣，都可以不寫
//   - 文字最多 1000 字。語氣用一句話描述。
//   - 可以用的聲音寫在 shell/ai_speak.py。名字不對時，message 會列出可以用的名字。
//   - 網頁要寫明這是 AI 的聲音。
//   - 播新的以前，先停止舊的，不然兩個聲音會一起播。
//
// 例子：
//   let sound = null;
//   stopButton.onclick = () => sound?.stop();
//   speakButton.onclick = async () => {
//     sound?.stop();
//     speakButton.disabled = true;
//     message.textContent = "處理中…";
//     try {
//       sound = await ai.speak(intro.textContent);
//       message.textContent = "這是 AI 的聲音";
//     } catch (e) {
//       message.textContent = e.message;
//     } finally {
//       speakButton.disabled = false;
//     }
//   };

const ai = (() => {
  const fail = (message, code) => Object.assign(new Error(message), { code });

  // 送到殼層。成功時回傳 Response，失敗時丟出有 code 的 Error。
  async function send(path, type, body) {
    let response;
    try {
      response = await fetch(path, { method: "POST", headers: { "Content-Type": type }, body });
    } catch {   // VCStage does not run, or it stopped during the call
      throw fail("連不到本機程式，請確認終端機裡的程式還在執行。", "network");
    }
    if (!response.ok) {   // the shell's Chinese text is in error
      const result = await response.json().catch(() => ({}));
      throw fail(result.error || `沒有成功（HTTP ${response.status}）。`, result.code || "failed");
    }
    return response;
  }

  const sendJson = (path, values) => send(path, "application/json", JSON.stringify(values));

  async function decide(kind, text, question, names = {}) {
    const response = await sendJson("/api/ai/decide",
      { text: String(text ?? ""), kind, question: String(question ?? ""), ...names });
    return response.json().catch(() => {
      throw fail("答案沒有傳完，請再試一次。", "network");
    });
  }

  const texts = (list) => Array.isArray(list) ? list.map(String) : list;   // the shell refuses what is no list

  const yesNo = (text, question) => decide("yes_no", text, question);
  const choose = (text, question, options) => decide("choose", text, question, { options: texts(options) });
  const score = (text, question, levels) => decide("score", text, question, { levels: texts(levels) });

  async function speak(text, { voice, tone } = {}) {
    const response = await sendJson("/api/ai/speak", { text: String(text ?? ""), voice, tone });
    const blob = await response.blob().catch(() => {
      throw fail("聲音沒有傳完，請再試一次。", "network");
    });
    const url = URL.createObjectURL(blob);
    const audio = new Audio(url);
    let end;
    const finished = new Promise((resolve) => { end = resolve; });
    audio.onended = audio.onerror = () => end();
    finished.then(() => URL.revokeObjectURL(url));
    try {
      await audio.play();   // it returns when the sound starts
    } catch (e) {
      end();
      throw e.name === "NotAllowedError"
        ? fail("瀏覽器還不讓這個網頁發出聲音。請在網頁上按一下，再試一次。", "sound_blocked")
        : fail("瀏覽器播不出這個聲音，請再試一次。", "failed");
    }
    return {
      finished,
      stop() {
        audio.pause();
        end();
      },
    };
  }

  return {
    yesNo,
    choose,
    score,
    speak,
  };
})();
