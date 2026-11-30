/* 「幫我整理重點卡」：呼叫後端產生卡片，成功後打開卡片頁。只有後端回成功才換頁。 */
(function () {
  var btn = document.getElementById("make-card");
  if (!btn) return;
  var msg = document.getElementById("card-msg");
  btn.addEventListener("click", function () {
    btn.disabled = true;
    msg.textContent = "AI 正在依你的錯題整理重點，大約 30～60 秒…";
    // 重點卡要比較久：等到 110 秒才放棄
    var wait = B2.thinking(btn.closest(".row").parentNode.insertBefore(document.createElement("div"), btn.closest(".row").nextSibling),
      { label: "助理正在整理重點卡", giveUpMs: 110000, onGiveUp: function () { msg.textContent = B2.GIVE_UP_MSG; btn.disabled = false; } });
    B2.api("/me/study-cards", { method: "POST", body: {}, timeoutMs: 110000 }).then(function (res) {
      if (!wait.stop()) return;
      if (res.ok) { location.href = res.data.url; return; }
      msg.textContent = B2.errMsg(res);
      btn.disabled = false;
    }, function () { if (!wait.stop()) return; msg.textContent = "網路不穩或等太久了，請再按一次。"; btn.disabled = false; });
  });
})();
