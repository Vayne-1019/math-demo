/* 錯題列表：篩選、已理解切換（卡片原位換掉，不重新整理頁面） */
(function () {
  var list = document.getElementById("list");
  var items = [];

  var cfg = B2.cfg;
  var units = cfg.units || [];
  var unitById = {};
  units.forEach(function (u) { unitById[u.id] = u; });
  function $(id) { return document.getElementById(id); }

  // 篩選全部在瀏覽器做：一次載入自己的錯題，選單後面的（數字）才算得出來
  function matches(p, skip) {
    var g = $("f-grade").value, u = $("f-unit").value, t = $("f-tag").value, st = $("f-status").value;
    if (skip !== "grade" && g && (p.unitId || "").slice(0, 2) !== g) return false;
    if (skip !== "unit" && skip !== "grade" && u && p.unitId !== u) return false;
    if (skip !== "tag" && t === "__NONE__" && p.tagIds.length) return false;
    if (skip !== "tag" && t && t !== "__NONE__" && p.tagIds.indexOf(t) < 0) return false;
    if (st && p.status !== st) return false;
    return true;
  }
  function countBy(keyFn, skip) {
    var c = {};
    items.forEach(function (p) { if (matches(p, skip)) { var k = keyFn(p); c[k] = (c[k] || 0) + 1; } });
    return c;
  }

  function fillFilters() {
    var gSel = $("f-grade"), uSel = $("f-unit"), g = gSel.value, u = uSel.value;
    var gc = countBy(function (p) { return (p.unitId || "").slice(0, 2); }, "grade");
    var total = 0; Object.keys(gc).forEach(function (k) { total += gc[k]; });
    gSel.innerHTML = '<option value="">全部（' + total + "）</option>" + (cfg.grades || []).map(function (x) {
      return '<option value="' + x.id + '">' + x.label + "（" + (gc[x.id] || 0) + "）</option>";
    }).join("");
    gSel.value = g;
    // 單元：依章分組，只列所選年級；顯示本人在該單元的錯題數
    var uc = countBy(function (p) { return p.unitId || ""; }, "unit");
    var html = '<option value="">全部單元</option>', chapter = null;
    units.forEach(function (x) {
      if (g && x.grade !== g) return;
      var label = (cfg.grades || []).filter(function (y) { return y.id === x.grade; })[0];
      var head = (g ? "" : (label ? label.label + " " : "")) + x.chapter;
      if (head !== chapter) { html += (chapter ? "</optgroup>" : "") + '<optgroup label="' + B2.esc(head) + '">'; chapter = head; }
      html += '<option value="' + x.id + '">' + B2.esc((g ? "" : (label ? label.label + " " : "")) + x.section + " " + x.title) + "（" + (uc[x.id] || 0) + "）</option>";
    });
    uSel.innerHTML = html + (chapter ? "</optgroup>" : "");
    uSel.value = (u && (!g || u.slice(0, 2) === g)) ? u : "";
    // 標籤：只列出自己錯題裡真的出現過的（後面是題數）；沒有標籤的歸「錯因待判定」
    var tSel = $("f-tag"), t = tSel.value, tc = {}, none = 0;
    items.forEach(function (p) {
      if (!matches(p, "tag")) return;
      if (!p.tagIds.length) none++;
      p.tagIds.forEach(function (k) { tc[k] = (tc[k] || 0) + 1; });
    });
    if (t && t !== "__NONE__" && !tc[t]) tc[t] = 0;
    var th = '<option value="">全部</option>' + Object.keys(tc).map(function (k) {
      return '<option value="' + B2.esc(k) + '">' + B2.esc(B2.tagLabel(k)) + "（" + tc[k] + "）</option>";
    }).join("");
    if (none || t === "__NONE__") th += '<option value="__NONE__">錯因待判定（' + none + "）</option>";
    tSel.innerHTML = th;
    tSel.value = t;
  }

  function card(p) {
    var cls = "card" + (p.selfUnderstood ? " understood" : "");
    var tags = p.tagIds.map(function (t) { return '<span class="badge">' + B2.esc(B2.tagLabel(t)) + "</span>"; }).join(" ");
    var mark = p.selfUnderstood ? ' <span class="badge">已理解・曾錯過</span>' : "";
    return '<div class="' + cls + '" data-id="' + B2.esc(p.id) + '">' +
      '<div class="row between"><a class="stretch" href="/student/problems/' + encodeURIComponent(p.id) + '">' + B2.unitBadge(p) + B2.mathify(p.questionText) + "</a>" +
      '<button type="button" data-act="understood">' + (p.selfUnderstood ? "取消標記" : "我已理解這個觀念") + "</button></div>" +
      '<div class="muted">' + B2.esc(B2.statusLabel[p.status] || p.status) +
      (p.lastResult ? " · 最近檢核：" + B2.esc(B2.resultLabel[p.lastResult]) : "") + mark + "</div>" +
      "<div>" + tags + "</div></div>";
  }

  function render() {
    var hide = document.getElementById("f-hide").checked;
    fillFilters();
    var shown = items.filter(function (p) { return matches(p) && !(hide && p.selfUnderstood); });
    if (!shown.length) {
      list.innerHTML = '<div class="card">' + (items.length ? "沒有符合條件的錯題。" :
        '目前還沒有問題紀錄。<a href="/student/problems/new">有不會的題目？來問</a>') + "</div>";
      return;
    }
    list.innerHTML = shown.map(card).join("");
    B2.renderMath(list);
  }

  function load() {
    return B2.api("/problems").then(function (res) {
      if (!res.ok) { list.innerHTML = '<div class="card err">' + B2.esc(B2.errMsg(res)) + "</div>"; return; }
      items = res.data; render();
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

  ["grade", "unit", "tag", "status"].forEach(function (k) { $("f-" + k).addEventListener("change", render); });
  document.getElementById("f-hide").addEventListener("change", render);
  load();
  B2.loadVideos(document.getElementById("videos"));
})();
