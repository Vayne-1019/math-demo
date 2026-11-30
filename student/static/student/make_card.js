/* 「幫我整理重點卡」：呼叫後端產生卡片，成功後打開卡片頁。只有後端回成功才換頁。 */
(function () {
  var btn = document.getElementById("make-card");
  if (!btn) return;
  var msg = document.getElementById("card-msg");
  btn.addEventListener("click", function () {
    btn.disabled = true;
    msg.textContent = "AI 正在依你的錯題整理重點，大約 30～60 秒…";
    B2.api("/me/study-cards", { method: "POST", body: {}, timeoutMs: 110000 }).then(function (res) {
      if (res.ok) { location.href = res.data.url; return; }
      msg.textContent = B2.errMsg(res);
      btn.disabled = false;
    }, function () { msg.textContent = "網路不穩或等太久了，請再按一次。"; btn.disabled = false; });
  });
})();
