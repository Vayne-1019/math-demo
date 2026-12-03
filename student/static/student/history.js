(function () {
  var list = document.getElementById("list");
  // 歷史 API 只回題目編號；另外抓自己的錯題清單，把編號換成題目文字、單元代號換成單元名稱
  Promise.all([B2.api("/me/history"), B2.api("/problems")]).then(function (rs) {
    var res = rs[0], probs = rs[1];
    if (!res.ok) { list.innerHTML = '<div class="card err">' + B2.esc(B2.errMsg(res)) + "</div>"; return; }
    if (!res.data.length) { list.innerHTML = '<div class="card">還沒有歷史紀錄。先到錯題本做一題同類題吧。</div>'; return; }
    var text = {}, unit = {};
    (probs.ok ? probs.data : []).forEach(function (p) {
      text[p.id] = p.questionText;
      if (p.unitId) unit[p.unitId] = B2.unitLabel(p.unitId, p.unitTitle);
    });
    list.innerHTML = res.data.map(function (h) {
      return '<div class="card"><strong>' + B2.esc(h.tagId ? B2.tagLabel(h.tagId) : "錯因待判定") + "</strong>　錯過 " + h.count + " 次" +
        '<div class="muted">' + B2.esc(unit[h.unitId] || "未分類單元") + "，最近一次 " + B2.esc(B2.fmtTime(h.lastDate)) +
        (h.lastResult ? "，" + B2.esc(B2.resultLabel[h.lastResult]) : "") +
        (h.lastAssistLevel ? "（" + B2.esc(B2.assistLabel[h.lastAssistLevel]) + "）" : "") + "</div>" +
        '<ul class="qlist">' + h.problemIds.map(function (id) {
          return '<li><a href="/student/problems/' + encodeURIComponent(id) + '">' + (text[id] ? B2.mathify(text[id]) : "（題目已刪除）") + "</a></li>";
        }).join("") + "</ul></div>";
    }).join("");
    B2.renderMath(list);
  }, function () { list.innerHTML = '<div class="card err">網路不穩，請重新整理。</div>'; });
})();
