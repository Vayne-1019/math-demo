/* B2 共用：API 呼叫、CSRF、安全文字、KaTeX。原生 JS。 */
(function () {
  var cfgEl = document.getElementById("b2-config");
  var cfg = cfgEl ? JSON.parse(cfgEl.textContent) : { apiBase: "/api" };
  var B2 = (window.B2 = { cfg: cfg });

  // 開發用假身分：網址加 ?as=student-a 會記住（只有後端在 mock+DEBUG 時才認得）
  try {
    var as = new URLSearchParams(location.search).get("as");
    if (as) localStorage.setItem("b2.demoUser", as);
  } catch (e) {}

  B2.csrf = function () {
    var m = document.cookie.match(/(?:^|;\s*)csrftoken=([^;]+)/);
    return m ? decodeURIComponent(m[1]) : "";
  };

  B2.esc = function (s) {
    var d = document.createElement("div");
    d.textContent = s == null ? "" : String(s);
    return d.innerHTML;
  };

  // 題目純文字 → 數學片段包成 $…$ 交給 KaTeX（全形數字／運算子先轉半形，² ³ 轉上標）
  B2.mathify = window.mathify;

  // 等 AI 時的「助理正在想」泡泡：三個跳動的點＋名言（6 秒換一句），10 秒後加安撫文字，giveUpMs 到了呼叫 onGiveUp。
  // 回傳 {stop()}；stop() 後回傳 true 代表還沒放棄（呼叫端照常處理回覆），false 代表已經放棄（忽略遲到的回覆）。
  B2.thinking = function (parent, opts) {
    opts = opts || {};
    var Q = window.B2_QUOTES || [], qi = Math.floor(Math.random() * (Q.length || 1));
    var box = document.createElement("div");
    box.className = "msg thinking";
    box.setAttribute("role", "status");
    box.innerHTML = '<div class="th-head"><span class="dots" aria-hidden="true"><i></i><i></i><i></i></span>' +
      B2.esc(opts.label || "助理正在想") + '</div><div class="th-quote"></div><div class="th-slow" hidden>題目比較難，再等一下下…</div>';
    function quote() {
      if (!Q.length) return;
      var q = Q[qi++ % Q.length];
      box.querySelector(".th-quote").innerHTML = "「" + B2.esc(q.t.replace(/。$/, "")) + "」" +
        (q.e ? '<span class="th-explain">' + B2.esc(q.e) + "</span>" : "") + "<small>── " + B2.esc(q.s) + "</small>";
    }
    quote();
    parent.appendChild(box);
    if (parent.scrollHeight > parent.clientHeight) parent.scrollTop = parent.scrollHeight;
    box.scrollIntoView({ block: "nearest" });
    var live = true;
    var t1 = setInterval(quote, 9000);
    var t2 = setTimeout(function () { box.querySelector(".th-slow").hidden = false; }, 10000);
    var t3 = setTimeout(function () { end(); if (opts.onGiveUp) opts.onGiveUp(); }, opts.giveUpMs || 60000);
    function end() { if (!live) return; live = false; clearInterval(t1); clearTimeout(t2); clearTimeout(t3); box.remove(); }
    return { stop: function () { var was = live; end(); return was; } };
  };
  B2.GIVE_UP_MSG = "等太久了，請再按一次。";

  B2.renderMath = function (el) {
    if (window.renderMathInElement) {
      renderMathInElement(el || document.body, {
        delimiters: [{ left: "$$", right: "$$", display: true }, { left: "$", right: "$", display: false }],
      });
    } else {
      window.addEventListener("load", function () { B2.renderMath(el); });
    }
  };

  // 回傳 {ok, status, data}；網路錯誤或逾時 → 丟出 {network:true}
  B2.api = function (path, opts) {
    opts = opts || {};
    var headers = { Accept: "application/json" };
    var method = opts.method || "GET";
    if (method !== "GET") {
      if (!opts.form) headers["Content-Type"] = "application/json";  // 上傳檔案時交給瀏覽器設定 multipart
      headers["X-CSRFToken"] = B2.csrf();
    }
    var ctrl = new AbortController();
    var timer = setTimeout(function () { ctrl.abort(); }, opts.timeoutMs || 10000);
    return fetch(cfg.apiBase + path, {
      method: method, headers: headers, credentials: "same-origin", signal: ctrl.signal,
      body: opts.form || (opts.body ? JSON.stringify(opts.body) : undefined),
    }).then(function (r) {
      clearTimeout(timer);
      return r.json().catch(function () { return null; }).then(function (data) {
        return { ok: r.ok, status: r.status, data: data };
      });
    }, function () {
      clearTimeout(timer);
      throw { network: true };
    });
  };

  B2.errMsg = function (res) {
    return (res && res.data && res.data.error && res.data.error.message) || "發生錯誤，請稍後再試";
  };

  // 單元完整名稱：「一上｜一元一次方程式・應用問題」（只寫「應用問題」學生分不出是哪一章）
  B2.unitLabel = function (id, fallback) {
    var u = (cfg.units || []).filter(function (x) { return x.id === id; })[0];
    if (!u) return fallback || "未分類單元";
    var g = (cfg.grades || []).filter(function (x) { return x.id === u.grade; })[0];
    var ch = String(u.chapter || "").replace(/^第\s*\d+\s*章\s*/, "");
    return (g ? g.label + "｜" : "") + (ch && ch !== u.title ? ch + "・" : "") + u.title;
  };
  B2.unitBadge = function (p) {
    return '<span class="badge unit">' + B2.esc(p.unitId ? B2.unitLabel(p.unitId, p.unitTitle) : "未分類單元") + "</span> ";
  };
  B2.tagLabel = function (id) { return (cfg.tagLabels && cfg.tagLabels[id]) || id; };

  B2.resultLabel = { PASSED: "通過", FAILED: "未通過", UNDETERMINED: "無法判定", PENDING_REVIEW: "待覆核" };
  B2.statusLabel = { OPEN: "未通過檢核", PASSED_ONCE: "已通過一次", PENDING_REVIEW: "待覆核" };
  B2.assistLabel = { INDEPENDENT: "獨立完成", AFTER_HINT: "提示後", AFTER_SOLUTION: "看詳解後" };
  B2.fmtTime = function (iso) {
    try { return new Date(iso).toLocaleString("zh-TW", { timeZone: "Asia/Taipei" }); } catch (e) { return iso || ""; }
  };

  // 影片推薦卡：整合後由伺服器端用 B6 元件（videos/_recommend_card.html）產生；這裡只在沒有伺服器卡片時退回簡易版
  B2.loadVideos = function (box) {
    if (!box || box.dataset.server === "1") return;
    B2.api("/me/video-recommendations").then(function (res) {
      if (!res.ok || !res.data || !res.data.length) { box.innerHTML = ""; return; }
      box.innerHTML = res.data.map(function (v) {
        return '<div class="card"><strong>' + B2.esc(v.title) + '</strong>' +
          (v.isDemo ? ' <span class="badge">示範連結</span>' : "") +
          '<div class="muted">' + B2.esc(v.reason) + "</div></div>";
      }).join("");
    }, function () { box.innerHTML = ""; });
  };
})();
