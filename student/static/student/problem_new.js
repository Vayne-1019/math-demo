/* 「我有問題」：選檔即上傳（一個檔一個請求），送出時帶 attachmentIds。只有後端回成功才說已送出。 */
(function () {
  var $ = function (id) { return document.getElementById(id); };
  var msg = $("msg"), list = $("filelist"), input = $("files"), drop = $("drop");
  var files = [];  // {key, name, status: "uploading"|"done"|"error", id, previewUrl, isPdf, error}
  var seq = 0;
  function show(t, cls) { msg.hidden = false; msg.className = "status " + (cls || ""); msg.textContent = t; }

  function render() {
    list.innerHTML = files.map(function (f) {
      var thumb = f.isPdf ? '<div class="pdf">PDF</div>' : '<img alt="" src="' + f.previewUrl + '">';
      var st = f.status === "uploading" ? '<span class="st">上傳中…</span>'
        : f.status === "error" ? '<span class="st err">' + B2.esc(f.error) + "</span>" : '<span class="st">已上傳</span>';
      return '<li>' + thumb + '<span class="name">' + B2.esc(f.name) + "</span>" + st +
        '<button type="button" data-key="' + f.key + '" aria-label="移除 ' + B2.esc(f.name) + '">×</button></li>';
    }).join("");
  }

  function upload(file) {
    var f = { key: ++seq, name: file.name, status: "uploading", isPdf: /pdf$/i.test(file.type) || /\.pdf$/i.test(file.name),
      previewUrl: URL.createObjectURL(file) };
    files.push(f); render();
    var form = new FormData(); form.append("file", file);
    B2.api("/uploads", { method: "POST", form: form, timeoutMs: 60000 }).then(function (res) {
      if (res.ok) { f.status = "done"; f.id = res.data.id; } else { f.status = "error"; f.error = B2.errMsg(res); }
      render();
    }, function () { f.status = "error"; f.error = "網路不穩，請移除後重傳"; render(); });
  }
  function addFiles(fl) { Array.prototype.forEach.call(fl, upload); }

  drop.addEventListener("click", function () { input.click(); });
  drop.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); input.click(); } });
  input.addEventListener("change", function () { addFiles(this.files); this.value = ""; });
  ["dragenter", "dragover"].forEach(function (t) {
    drop.addEventListener(t, function (e) { e.preventDefault(); drop.classList.add("over"); });
  });
  ["dragleave", "drop"].forEach(function (t) {
    drop.addEventListener(t, function (e) { e.preventDefault(); drop.classList.remove("over"); });
  });
  drop.addEventListener("drop", function (e) { addFiles(e.dataTransfer.files); });
  list.addEventListener("click", function (e) {
    var b = e.target.closest("button[data-key]");
    if (!b) return;
    files = files.filter(function (f) { return String(f.key) !== b.dataset.key; });
    render();
  });

  $("f").addEventListener("submit", function (e) {
    e.preventDefault();
    if (files.some(function (f) { return f.status === "uploading"; })) { show("檔案還在上傳，等一下再送出。", "err"); return; }
    if (files.some(function (f) { return f.status === "error"; })) { show("有檔案上傳失敗，請先移除或重傳。", "err"); return; }
    var q = $("q").value.trim(), ids = files.map(function (f) { return f.id; });
    if (!q && !ids.length) { show("請上傳題目照片，或打出題目。", "err"); return; }
    var body = { questionText: q, attachmentIds: ids };
    if ($("desc").value.trim()) body.description = $("desc").value.trim();
    if ($("oa").value.trim()) body.originalAnswer = $("oa").value.trim();
    $("go").disabled = true;
    show("送出中…");
    B2.api("/problems", { method: "POST", body: body }).then(function (res) {
      if (res.ok) {  // 只有後端回成功才說已送出
        show("已送出，前往這一題…", "ok");
        location.href = "/student/problems/" + encodeURIComponent(res.data.id);
      } else { show("尚未送出：" + B2.errMsg(res), "err"); $("go").disabled = false; }
    }, function () { show("網路不穩，尚未送出，請再按一次。", "err"); $("go").disabled = false; });
  });
})();
