(function () {
  var $ = function (id) { return document.getElementById(id); };
  var msg = $("msg");
  function show(t, cls) { msg.hidden = false; msg.className = "status " + (cls || ""); msg.textContent = t; }

  $("photo").addEventListener("change", function () {
    var f = this.files[0];
    $("confirm").hidden = !f;
    $("preview").innerHTML = "";
    if (f) {
      var img = document.createElement("img");
      img.style.maxWidth = "100%"; img.style.maxHeight = "200px"; img.alt = "題目照片預覽";
      img.src = URL.createObjectURL(f);
      $("preview").appendChild(img);
      $("ocr").value = $("q").value;  // 辨識結果為空，預設帶入學生已輸入的文字
    }
  });

  $("f").addEventListener("submit", function (e) {
    e.preventDefault();
    var q = $("q").value.trim(), ocr = $("ocr").value.trim();
    var needOcr = !$("confirm").hidden;
    if (needOcr && !ocr) { show("請先在確認卡輸入題目文字。", "err"); return; }
    var text = needOcr ? ocr : q;
    if (!text) { show("請輸入題目。", "err"); return; }
    var body = { questionText: text };
    if ($("oa").value.trim()) body.originalAnswer = $("oa").value.trim();
    if (needOcr) body.confirmedOcrText = ocr;
    $("go").disabled = true;
    show("建立中…");
    B2.api("/problems", { method: "POST", body: body }).then(function (res) {
      if (res.ok) {  // 只有後端回成功才說已建立
        show("已建立，前往錯題頁…", "ok");
        location.href = "/student/problems/" + encodeURIComponent(res.data.id);
      } else { show("尚未建立：" + B2.errMsg(res), "err"); $("go").disabled = false; }
    }, function () { show("網路不穩，尚未建立，請再按一次。", "err"); $("go").disabled = false; });
  });
})();
