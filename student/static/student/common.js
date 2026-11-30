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
  B2.mathify = function (text) {
    var t = text == null ? "" : String(text);
    if (t.indexOf("$") >= 0) return B2.esc(t);
    t = t.replace(/[０-９Ａ-Ｚａ-ｚ＋＝－（）／＜＞]/g, function (c) {
      return String.fromCharCode(c.charCodeAt(0) - 0xFEE0);
    }).replace(/[−–]/g, "-").replace(/²/g, "^2").replace(/³/g, "^3");
    var out = "", re = /[A-Za-z0-9+\-=()^×÷*\/.<>≤≥√π ,]+/g, last = 0, m;
    while ((m = re.exec(t))) {
      var raw = m[0], core = raw.replace(/^[\s,.]+|[\s,.]+$/g, "");
      if (!/[A-Za-z0-9]/.test(core)) continue;
      var start = m.index + raw.indexOf(core);
      out += B2.esc(t.slice(last, start));
      var tex = core.replace(/×|\*/g, "\\times ").replace(/÷/g, "\\div ").replace(/≤/g, "\\le ").replace(/≥/g, "\\ge ")
        .replace(/π/g, "\\pi ").replace(/√(\d+|[A-Za-z])/g, "\\sqrt{$1}");
      out += "$" + B2.esc(tex) + "$";
      last = start + core.length;
    }
    return out + B2.esc(t.slice(last));
  };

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
