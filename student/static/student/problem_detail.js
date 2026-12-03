(function () {
  var $ = function (id) { return document.getElementById(id); };
  var pid = B2.cfg.problemId;
  var P = null, stuck = "", currentCq = null, lastChat = "";
  // 與 core/schemas/answer.py 的 ANSWER_PATTERN 完全相同的規則
  var ANSWER_RE = /^-?[0-9]{1,6}(\/[1-9][0-9]{0,5})?$/;
  var ANSWER_MSG = "請輸入整數或分數，例如 -3 或 5/2";
  var WHY_MSG = "請用一句話說明你的想法（至少 4 個字）";

  // 選擇題的「(D)」和後面的算式綁在一起，手機上才不會「(D)」在行尾、算式掉到下一行
  function keepOptions(html) {
    return html.replace(/\(([A-H])\)\s*(\$[^$]+\$)/g, '<span class="opt">($1) $2</span>');
  }

  // ---------- 題目與已理解 ----------
  function renderProblem() {
    var top = $("top");
    top.className = "card" + (P.selfUnderstood ? " understood" : "");
    $("problem").innerHTML =
      '<div class="muted">' + B2.unitBadge(P) + B2.esc(B2.statusLabel[P.status] || P.status) +
      (P.selfUnderstood ? ' <span class="badge">已理解・曾錯過</span>' : "") + " " +
      P.tagIds.map(function (t) { return '<span class="badge">' + B2.esc(B2.tagLabel(t)) + "</span>"; }).join(" ") + "</div>" +
      '<p class="q">' + keepOptions(B2.mathify(P.questionText)) + "</p>" +
      (P.attachments && P.attachments.length ? '<div class="attach">' + P.attachments.map(function (a) {
        var img = /^image\//.test(a.mimeType) ? '<img alt="" src="' + B2.esc(a.url) + '">' : "";
        return '<a href="' + B2.esc(a.url) + '" target="_blank" rel="noopener">' + img + B2.esc(a.filename) + "</a>";
      }).join("") + "</div>" : "") +
      (P.description ? '<div class="desc">我卡在：' + B2.esc(P.description) + "</div>" : "") +
      '<div class="row"><button type="button" id="b-und">' + (P.selfUnderstood ? "取消標記" : "我已理解這個觀念") + "</button>" +
      '<button type="button" id="b-del" class="danger">刪除這題</button></div>';
    $("attempts").textContent = P.lastResult
      ? "最近一次檢核結果：" + B2.resultLabel[P.lastResult] + "（歷次明細待後端詳情 API，待確認）"
      : "還沒有檢核紀錄。";
    B2.renderMath($("problem"));
  }

  $("top").addEventListener("click", function (e) {
    if (e.target.closest("#b-del")) {
      if (!confirm("確定要刪除這一題嗎？照片、AI 對話和檢核紀錄會一起刪掉，刪了不能復原。")) return;
      B2.api("/problems/" + encodeURIComponent(pid) + "/delete", { method: "POST", body: {} }).then(function (res) {
        if (!res.ok) { alert("尚未刪除：" + B2.errMsg(res)); return; }
        location.href = "/student/problems";
      }, function () { alert("網路不穩，尚未刪除。"); });
      return;
    }
    if (!e.target.closest("#b-und")) return;
    var want = !P.selfUnderstood;
    if (want && P.status !== "PASSED_ONCE" && !confirm("建議先做一題同類題確認喔。仍要標記為已理解嗎？")) return;
    B2.api("/problems/" + encodeURIComponent(pid) + "/understood", { method: "POST", body: { understood: want } })
      .then(function (res) {
        if (!res.ok) { alert(B2.errMsg(res)); return; }
        P = res.data; renderProblem();
      }, function () { alert("網路不穩，尚未更新。"); });
  });

  function loadProblem(then) {
    B2.api("/problems").then(function (res) {
      if (!res.ok) { $("problem").innerHTML = '<span class="err">' + B2.esc(B2.errMsg(res)) + "</span>"; return; }
      P = res.data.filter(function (x) { return x.id === pid; })[0];
      if (!P) { $("problem").innerHTML = '<span class="err">找不到這一題。</span>'; return; }
      renderProblem();
      if (then) then();
    }, function () { $("problem").innerHTML = '<span class="err">網路不穩，請重新整理。</span>'; });
  }

  // ---------- 上傳後的引導：讀題 →（多題時勾選）→ 自動給第一個提示 ----------
  var A = null;  // 後端的引導狀態 {guidedCount, unlockAfter, solutionUnlocked, startedChat, needsRead}
  function api(path, body) {
    return B2.api("/problems/" + encodeURIComponent(pid) + path,
      body ? { method: "POST", body: body, timeoutMs: 60000 } : {});
  }
  function setAssist(a) {
    if (!a) return;
    A = a;
    $("b-sol").hidden = !a.solutionUnlocked;
    $("b-sol").style.display = a.solutionUnlocked ? "" : "none";  // 頁面樣式會蓋過 hidden，另外直接藏
    var left = a.unlockAfter - a.guidedCount;
    $("sol-note").textContent = a.solutionUnlocked ? "" : "再拿 " + left + " 次提示或追問，就可以看詳解。";
  }
  function startGuide() {
    if (A && !A.startedChat) { A.startedChat = true; chat("HINT", "請給我提示"); }
  }
  function showPick(qs) {
    var box = $("pick");
    box.hidden = false;
    box.innerHTML = "<h2>這張照片裡有 " + qs.length + " 題，要問哪幾題？</h2>" +
      '<p class="muted">勾選做錯、想問的題目；每一題會變成一筆錯題，各自有自己的提示。</p>' +
      qs.map(function (q, i) {
        return '<label class="pick-q"><input type="checkbox" data-i="' + i + '"' + (qs.length <= 3 ? " checked" : "") + '> <strong>' +
          B2.esc(q.label || "第 " + (i + 1) + " 題") + "</strong>　<span>" + B2.mathify(q.text) + "</span></label>";
      }).join("") +
      '<div class="row"><button type="button" class="primary" id="b-pick">開始問這幾題</button></div><div id="pick-err" class="err"></div>';
    B2.renderMath(box);
    $("b-pick").onclick = function () {
      var chosen = qs.filter(function (q, i) { return box.querySelector('input[data-i="' + i + '"]').checked; });
      if (!chosen.length) { $("pick-err").textContent = "至少勾一題。"; return; }
      $("b-pick").disabled = true;
      api("/split", { questions: chosen }).then(function (res) {
        if (!res.ok) { $("b-pick").disabled = false; $("pick-err").textContent = "尚未建立：" + B2.errMsg(res); return; }
        P = res.data.problem; renderProblem(); setAssist(res.data.assist);
        box.innerHTML = res.data.others.length
          ? "<p>另外 " + res.data.others.length + " 題已經加到錯題本：</p><ul>" + res.data.others.map(function (o) {
              return '<li><a href="/student/problems/' + encodeURIComponent(o.id) + '">' + B2.unitBadge(o) + B2.mathify(o.questionText) + "</a></li>";
            }).join("") + "</ul>"
          : "";
        box.hidden = !res.data.others.length;
        B2.renderMath(box);
        startGuide();
      }, function () { $("b-pick").disabled = false; $("pick-err").textContent = "網路不穩，尚未建立，請再按一次。"; });
    };
  }
  function readThenGuide() {
    var box = $("pick");
    box.hidden = false;
    var wait = B2.thinking(box, { label: "助理正在讀題", onGiveUp: function () { box.hidden = true; startGuide(); } });
    api("/read", {}).then(function (res) {
      if (!wait.stop()) return;
      box.hidden = true; box.innerHTML = "";
      if (res.ok) {
        setAssist(res.data.assist);
        if (res.data.problem) { P = res.data.problem; renderProblem(); }
        if (res.data.questions.length > 1) { showPick(res.data.questions); return; }
      }
      startGuide();  // 讀題失敗也不擋學生：直接開始提示
    }, function () { if (wait.stop()) { box.hidden = true; startGuide(); } });
  }
  function initGuide() {
    api("/assist").then(function (res) {
      if (!res.ok) return;
      setAssist(res.data);
      if (res.data.needsRead) readThenGuide(); else startGuide();
    });
  }

  // ---------- 卡在第幾步 ----------
  $("stuck").addEventListener("click", function (e) {
    var b = e.target.closest("button[data-step]");
    if (!b) return;
    var on = b.classList.contains("on");
    Array.prototype.forEach.call($("stuck").querySelectorAll("button"), function (x) { x.classList.remove("on"); });
    if (!on) { b.classList.add("on"); stuck = b.dataset.step; $("stuck-other").value = ""; } else stuck = "";
  });
  $("stuck-other").addEventListener("input", function () {
    Array.prototype.forEach.call($("stuck").querySelectorAll("button"), function (x) { x.classList.remove("on"); });
    stuck = this.value.trim();
  });

  // ---------- 聊天 ----------
  function addMsg(html, me) {
    var d = document.createElement("div");
    d.className = "msg" + (me ? " me" : "");
    if (me) d.textContent = html; else d.innerHTML = html;  // AI 回覆是後端已清理的 html
    $("chat").appendChild(d);
    $("chat").scrollTop = $("chat").scrollHeight;
    if (!me) B2.renderMath(d);
  }
  function chat(action, text) {
    $("chat-err").textContent = "";
    var body = { message: text, action: action };
    if (stuck) body.stuckStep = stuck.slice(0, 100);
    addMsg(text, true);
    ["b-hint", "b-sol", "b-ask"].forEach(function (i) { $(i).disabled = true; });
    var enable = function () { ["b-hint", "b-sol", "b-ask"].forEach(function (i) { $(i).disabled = false; }); };
    var wait = B2.thinking($("chat"), { onGiveUp: function () { enable(); $("chat-err").textContent = B2.GIVE_UP_MSG; } });
    var done = function () { var ok = wait.stop(); if (ok) enable(); return ok; };
    B2.api("/problems/" + encodeURIComponent(pid) + "/chat", { method: "POST", body: body, timeoutMs: 60000 })
      .then(function (res) {
        if (!done()) return;
        if (!res.ok) {
          $("chat-err").textContent = B2.errMsg(res) + "（可以再按一次重試）";
          if (A && action === "HINT" && !A.guidedCount) A.startedChat = false;
          return;
        }
        addMsg(res.data.html, false);
        api("/assist").then(function (r) { if (r.ok) setAssist(r.data); });
        if (res.data.mode === "mock") $("chat-err").textContent = "";
      }, function () { if (done()) $("chat-err").textContent = "網路不穩，AI 沒有回應，可以再按一次重試。"; });
  }
  $("b-hint").onclick = function () { chat("HINT", "請給我提示"); };
  $("b-sol").onclick = function () { chat("SOLUTION", "請給我詳解"); };
  $("b-ask").onclick = function () {
    var t = $("ask").value.trim();
    if (!t) { $("chat-err").textContent = "請先寫下想問的內容。"; return; }
    chat("ASK", t); $("ask").value = "";
  };

  // ---------- 打算式的小幫手：符號按鈕插入到游標位置、說明彈窗 ----------
  var caret = null;  // 記住輸入框游標（點小框時輸入框會失焦）
  $("ask").addEventListener("blur", function () { caret = [this.selectionStart, this.selectionEnd]; });
  function insert(ins, back) {
    var box = $("ask"), c = caret || [box.value.length, box.value.length];
    box.value = box.value.slice(0, c[0]) + ins + box.value.slice(c[1]);
    var pos = c[0] + ins.length - (back || 0);
    caret = [pos, pos];
    box.focus(); box.setSelectionRange(pos, pos);
  }
  function showMini(id) {
    ["pow", "frac", "sqrt"].forEach(function (k) { $("mini-" + k).hidden = k !== id || !$("mini-" + k).hidden; });
    var first = { pow: "pow-base", frac: "frac-den", sqrt: "sqrt-in" }[id];
    if (!$("mini-" + id).hidden) $(first).focus();
  }
  document.querySelectorAll(".math-keys [data-ins]").forEach(function (btn) {
    btn.onclick = function () { insert(btn.getAttribute("data-ins"), +(btn.getAttribute("data-back") || 0)); };
  });
  document.querySelectorAll(".math-keys [data-mini]").forEach(function (btn) {
    btn.onclick = function () { showMini(btn.getAttribute("data-mini")); };
  });
  B2.mathPow = function (base, exp) {  // 負數或算式當底數要加括號：(-7)^3
    base = String(base).trim(); exp = String(exp).trim();
    if (!base || !exp) return "";
    var wrap = !/^[0-9a-zA-Z.]+$/.test(base) && !/^\(.*\)$/.test(base);
    return (wrap ? "(" + base + ")" : base) + "^" + (/^[0-9a-zA-Z]+$/.test(exp) ? exp : "(" + exp + ")");
  };
  B2.mathFrac = function (num, den, neg) {
    num = String(num).trim(); den = String(den).trim();
    return num && den ? (neg ? "-" : "") + num + "/" + den : "";
  };
  B2.mathSqrt = function (x) {  // √5；算式要整個包住：√(2+3)
    x = String(x).trim();
    if (!x) return "";
    return "√" + (/^[0-9a-zA-Z.]+$/.test(x) || /^\(.*\)$/.test(x) ? x : "(" + x + ")");
  };
  $("sqrt-ok").onclick = function () {
    var t = B2.mathSqrt($("sqrt-in").value);
    if (!t) return;
    insert(t + " "); $("sqrt-in").value = ""; $("mini-sqrt").hidden = true;
  };
  $("pow-ok").onclick = function () {
    var t = B2.mathPow($("pow-base").value, $("pow-exp").value);
    if (!t) return;
    insert(t + " "); $("pow-base").value = $("pow-exp").value = ""; $("mini-pow").hidden = true;
  };
  $("frac-ok").onclick = function () {
    var t = B2.mathFrac($("frac-num").value, $("frac-den").value, $("frac-neg").checked);
    if (!t) return;
    insert(t + " "); $("frac-num").value = $("frac-den").value = ""; $("frac-neg").checked = false; $("mini-frac").hidden = true;
  };
  $("b-mathhelp").onclick = function () {
    var d = $("math-help");
    if (d.showModal) d.showModal(); else d.setAttribute("open", "");
  };
  $("b-mathhelp-close").onclick = function () {
    var d = $("math-help");
    if (d.close) d.close(); else d.removeAttribute("open");
  };

  // ---------- 同類題檢核 ----------
  $("b-new").onclick = function () {
    $("b-new").disabled = true;
    $("result").innerHTML = "";
    var wait = B2.thinking($("result"), { label: "助理正在出題", onGiveUp: function () {
      $("b-new").disabled = false; $("result").innerHTML = '<span class="err">' + B2.GIVE_UP_MSG + "</span>"; } });
    B2.api("/problems/" + encodeURIComponent(pid) + "/check-question", { method: "POST", body: {}, timeoutMs: 60000 })
      .then(function (res) {
        if (!wait.stop()) return;
        $("b-new").disabled = false;
        if (!res.ok) { $("result").innerHTML = '<span class="err">' + B2.esc(B2.errMsg(res)) + "（可以再試一次）</span>"; return; }
        currentCq = res.data.checkQuestionId;
        $("cq-text").innerHTML = B2.mathify(res.data.questionText) + (res.data.mode === "mock" ? ' <span class="badge">模擬模式</span>' : "");
        $("cq").hidden = false; $("result").innerHTML = ""; $("save").hidden = true;
        $("ans").value = ""; $("why").value = "";
        B2.renderMath($("cq-text"));
      }, function () { if (!wait.stop()) return; $("b-new").disabled = false; $("result").innerHTML = '<span class="err">網路不穩，請再試一次。</span>'; });
  };

  function validate() {
    var a = $("ans").value.trim(), w = $("why").value.trim(), ok = true;
    $("ans-err").textContent = ANSWER_RE.test(a) ? "" : ANSWER_MSG;
    $("why-err").textContent = (w.length >= 4 && w.length <= 200) ? "" : WHY_MSG;
    ok = ANSWER_RE.test(a) && w.length >= 4 && w.length <= 200;
    return ok ? { answer: a, reasoning: w } : null;
  }
  $("ans").addEventListener("input", function () {
    $("ans-err").textContent = !this.value.trim() || ANSWER_RE.test(this.value.trim()) ? "" : ANSWER_MSG;
  });

  function showStatus(state, info) {
    var s = $("save");
    s.hidden = false;
    if (state === "saving") { s.innerHTML = "保存中…"; $("b-submit").disabled = true; return; }
    $("b-submit").disabled = false;
    if (state === "saved") { s.innerHTML = '<span class="ok">已保存</span>'; showResult(info); return; }
    if (state === "rejected") { s.innerHTML = '<span class="err">尚未保存：' + B2.esc(info.message) + "</span>"; return; }
    s.innerHTML = '<span class="err">尚未保存</span>（' + B2.esc(info.message || "") + '） <button type="button" id="b-retry">重試</button>';
    $("b-retry").onclick = function () { send(true); };
  }

  function showResult(r) {
    var h = "";
    if (r.result === "PASSED") h = '<p><span class="stamp">通過</span></p>';
    else if (r.result === "FAILED") h = '<p><span class="stamp fail">再練習</span></p>';
    else if (r.result === "PENDING_REVIEW") h = "<p><strong>待覆核</strong>：老師會再幫你看一下。</p>";
    else h = "<p><strong>無法判定</strong></p>";
    if (r.feedback) h += "<p>" + B2.esc(r.feedback) + "</p>";
    if (r.result === "FAILED" && r.matchedWrongTag) h += "<p>可能的錯因：<span class=\"badge\">" + B2.esc(B2.tagLabel(r.matchedWrongTag)) + "</span></p>";
    h += '<p class="muted">協助程度：' + B2.esc(B2.assistLabel[r.assistLevel] || r.assistLevel) + (r.duplicated ? "（重送，沿用既有紀錄）" : "") + "</p>";
    $("result").innerHTML = h;
    loadProblem();
  }

  var lastPayload = null;
  function send(resume) {
    if (!resume) {
      var v = validate();
      if (!v) return;
      lastPayload = { checkQuestionId: currentCq, answer: v.answer, reasoning: v.reasoning };
    }
    B2Submit.submit(lastPayload, { onStatus: showStatus }, !!resume);
  }
  $("cq-form").addEventListener("submit", function (e) { e.preventDefault(); send(false); });

  // 重新整理後若有尚未收到結果的提交，提示學生並可重試（用同一個 submissionId）
  var pend = B2Submit.pending();
  if (pend && pend.payload) {
    lastPayload = pend.payload; currentCq = pend.payload.checkQuestionId;
    showStatus("unsaved", { message: "上次送出尚未確認保存" });
  }

  loadProblem(initGuide);
  B2.loadVideos($("videos"));
})();
