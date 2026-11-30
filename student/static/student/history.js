(function () {
  var list = document.getElementById("list");
  B2.api("/me/history").then(function (res) {
    if (!res.ok) { list.innerHTML = '<div class="card err">' + B2.esc(B2.errMsg(res)) + "</div>"; return; }
    if (!res.data.length) { list.innerHTML = '<div class="card">還沒有歷史紀錄。</div>'; return; }
    list.innerHTML = res.data.map(function (h) {
      return '<div class="card"><strong>' + B2.esc(h.tagId ? B2.tagLabel(h.tagId) : "錯因待判定") + "</strong> × " + h.count +
        '<div class="muted">單元：' + B2.esc(h.unitId || "未分類") + " · 最近：" + B2.esc(B2.fmtTime(h.lastDate)) +
        (h.lastResult ? " · " + B2.esc(B2.resultLabel[h.lastResult]) : "") +
        (h.lastAssistLevel ? " · " + B2.esc(B2.assistLabel[h.lastAssistLevel]) : "") + "</div>" +
        "<div>" + h.problemIds.map(function (id) {
          return '<a href="/student/problems/' + encodeURIComponent(id) + '">題目 ' + B2.esc(id) + "</a>";
        }).join(" · ") + "</div></div>";
    }).join("");
  }, function () { list.innerHTML = '<div class="card err">網路不穩，請重新整理。</div>'; });
})();
