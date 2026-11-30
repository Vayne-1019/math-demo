/* 保存狀態（D4、必測 #7 #8 #9）。
 * 規則：
 *  1. 送出前產生 submissionId（crypto.randomUUID），存 localStorage，直到收到結果才清除。
 *  2. 狀態：保存中 → 已保存／尚未保存（附重試）。
 *  3. 逾時或網路錯誤：先 GET by-submission 查；找到就顯示結果；找不到才用「同一個 submissionId」重送。
 *  4. 只有回應 saveStatus === "SAVED" 才顯示「已保存」。
 */
(function () {
  var KEY = "b2.pendingSubmission";

  function uuid() {
    if (window.crypto && crypto.randomUUID) return crypto.randomUUID();
    // 舊瀏覽器備援（不安全來源 http 非 localhost 時 randomUUID 可能不存在）
    return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, function (c) {
      var r = (crypto.getRandomValues(new Uint8Array(1))[0] & 15), v = c === "x" ? r : (r & 3) | 8;
      return v.toString(16);
    });
  }
  function load() { try { return JSON.parse(localStorage.getItem(KEY) || "null"); } catch (e) { return null; } }
  function save(p) { try { localStorage.setItem(KEY, JSON.stringify(p)); } catch (e) {} }
  function clear() { try { localStorage.removeItem(KEY); } catch (e) {} }

  var q = new URLSearchParams(location.search);
  var fakeTimeout = q.get("fakeTimeout") === "1";  // 只供假 API 手動測試

  // payload: {checkQuestionId, answer, reasoning}；ui: {onStatus(state, info)}
  // state: "saving" | "saved" | "unsaved" | "rejected"
  function submit(payload, ui, resume) {
    var pending = load();
    if (!resume || !pending || pending.payload.checkQuestionId !== payload.checkQuestionId) {
      pending = { submissionId: uuid(), payload: payload };
      save(pending);
    }
    return run(pending, ui);
  }

  function post(pending) {
    var body = Object.assign({ submissionId: pending.submissionId }, pending.payload);
    return B2.api("/check-attempts" + (fakeTimeout ? "?fakeTimeout=1" : ""), { method: "POST", body: body });
  }

  function handle(res, ui) {
    if (res.ok && res.data && res.data.saveStatus === "SAVED") {
      clear();
      ui.onStatus("saved", res.data);
      return res.data;
    }
    if (res.status >= 400 && res.status < 500 && res.status !== 408) {
      // 後端明確拒絕（例如格式錯誤）：沒有保存，也不需要重送同一筆
      clear();
      ui.onStatus("rejected", { message: B2.errMsg(res) });
      return null;
    }
    ui.onStatus("unsaved", { message: B2.errMsg(res) });
    return null;
  }

  function run(pending, ui) {
    ui.onStatus("saving", {});
    return post(pending).then(function (res) {
      // 504/502 等視同逾時：先查狀態
      if (res.status === 504 || res.status === 502 || res.status === 408) return recover(pending, ui);
      return handle(res, ui);
    }, function () {
      return recover(pending, ui);
    });
  }

  // 逾時／網路錯誤：先查「這個 submissionId 後端有沒有存」，沒有才用同一個 id 重送
  function recover(pending, ui) {
    return B2.api("/check-attempts/by-submission/" + pending.submissionId).then(function (res) {
      if (res.ok && res.data && res.data.found && res.data.attempt && res.data.attempt.saveStatus === "SAVED") {
        clear();
        ui.onStatus("saved", res.data.attempt);
        return res.data.attempt;
      }
      if (res.ok && res.data && res.data.found === false) {
        return post(pending).then(function (r2) { return handle(r2, ui); }, function () {
          ui.onStatus("unsaved", { message: "網路不穩，尚未保存" });
          return null;
        });
      }
      ui.onStatus("unsaved", { message: B2.errMsg(res) });
      return null;
    }, function () {
      ui.onStatus("unsaved", { message: "網路不穩，尚未保存" });
      return null;
    });
  }

  window.B2Submit = { submit: submit, pending: load, clear: clear };
})();
