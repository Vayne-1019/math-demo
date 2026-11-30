/* 錯題列表：篩選、已理解切換（卡片原位換掉，不重新整理頁面） */
(function () {
  var list = document.getElementById("list");
  var items = [];

  function qs() {
    var p = [];
    ["unit", "tag", "status"].forEach(function (k) {
      var v = document.getElementById("f-" + k).value;
      if (v) p.push((k === "unit" ? "unitId" : k === "tag" ? "tagId" : "status") + "=" + encodeURIComponent(v));
    });
    return p.length ? "?" + p.join("&") : "";
  }

  function card(p) {
    var cls = "card" + (p.selfUnderstood ? " understood" : "");
    var tags = p.tagIds.map(function (t) { return '<span class="badge">' + B2.esc(B2.tagLabel(t)) + "</span>"; }).join(" ");
    var mark = p.selfUnderstood ? ' <span class="badge">已理解・曾錯過</span>' : "";
    return '<div class="' + cls + '" data-id="' + B2.esc(p.id) + '">' +
      '<div class="row between"><a href="/student/problems/' + encodeURIComponent(p.id) + '">' + B2.esc(p.questionText) + "</a>" +
      '<button type="button" data-act="understood">' + (p.selfUnderstood ? "取消標記" : "我已理解這個觀念") + "</button></div>" +
      '<div class="muted">' + B2.esc(p.unitTitle || "未分類單元") + " · " + B2.esc(B2.statusLabel[p.status] || p.status) +
      (p.lastResult ? " · 最近檢核：" + B2.esc(B2.resultLabel[p.lastResult]) : "") + mark + "</div>" +
      "<div>" + tags + "</div></div>";
  }

  function render() {
    var hide = document.getElementById("f-hide").checked;
    var shown = items.filter(function (p) { return !(hide && p.selfUnderstood); });
    if (!shown.length) {
      list.innerHTML = '<div class="card">' + (items.length ? "沒有符合條件的錯題。" :
        '目前還沒有錯題。<a href="/student/problems/new">新增第一題</a>') + "</div>";
      return;
    }
    list.innerHTML = shown.map(card).join("");
    B2.renderMath(list);
  }

  function fillUnits() {
    var sel = document.getElementById("f-unit");
    if (sel.options.length > 1) return;
    var seen = {};
    items.forEach(function (p) {
      if (p.unitId && !seen[p.unitId]) {
        seen[p.unitId] = 1;
        var o = document.createElement("option");
        o.value = p.unitId; o.textContent = p.unitTitle || p.unitId; sel.appendChild(o);
      }
    });
  }

  function load() {
    return B2.api("/problems" + qs()).then(function (res) {
      if (!res.ok) { list.innerHTML = '<div class="card err">' + B2.esc(B2.errMsg(res)) + "</div>"; return; }
      items = res.data; fillUnits(); render();
    }, function () { list.innerHTML = '<div class="card err">網路不穩，請重新整理。</div>'; });
  }

  list.addEventListener("click", function (e) {
    var btn = e.target.closest("button[data-act=understood]");
    if (!btn) return;
    var id = btn.closest(".card").dataset.id;
    var p = items.filter(function (x) { return x.id === id; })[0];
    var want = !p.selfUnderstood;
    if (want && p.status !== "PASSED_ONCE" && !confirm("建議先做一題同類題確認喔。仍要標記為已理解嗎？")) return;
    btn.disabled = true;
    B2.api("/problems/" + encodeURIComponent(id) + "/understood", { method: "POST", body: { understood: want } })
      .then(function (res) {
        if (!res.ok) { alert(B2.errMsg(res)); btn.disabled = false; return; }
        // 只有後端成功才換卡片
        items = items.map(function (x) { return x.id === id ? res.data : x; });
        render();
      }, function () { alert("網路不穩，尚未更新。"); btn.disabled = false; });
  });

  ["unit", "tag", "status"].forEach(function (k) { document.getElementById("f-" + k).addEventListener("change", load); });
  document.getElementById("f-hide").addEventListener("change", render);
  load();
  B2.loadVideos(document.getElementById("videos"));
})();
