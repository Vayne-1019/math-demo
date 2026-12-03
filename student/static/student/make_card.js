/* 「幫我整理錯題卡」：呼叫後端產生卡片，成功後打開卡片頁。只有後端回成功才換頁。 */
(function () {
  var autoBtn = document.getElementById("make-card");
  var unitBtns = Array.prototype.slice.call(document.querySelectorAll(".make-unit"));
  var buttons = (autoBtn ? [autoBtn] : []).concat(unitBtns);
  if (!buttons.length) return;
  var msg = document.getElementById("card-msg");
  function setBusy(busy) { buttons.forEach(function (b) { b.disabled = busy; }); }
  function run(btn, unitId) {
    setBusy(true);
    msg.textContent = "AI 正在依你的錯題整理重點，大約 30～60 秒…";
    // 錯題卡要比較久：等到 110 秒才放棄
    var holder = document.createElement("div");
    msg.parentNode.parentNode.insertBefore(holder, msg.parentNode.nextSibling);
    var wait = B2.thinking(holder, { label: "助理正在整理錯題卡", giveUpMs: 110000,
      onGiveUp: function () { msg.textContent = B2.GIVE_UP_MSG; setBusy(false); } });
    B2.api("/me/study-cards", { method: "POST", body: unitId ? { unitId: unitId } : {}, timeoutMs: 110000 }).then(function (res) {
      if (!wait.stop()) return;
      if (res.ok && res.data.upToDate) {  // 沒有新錯題：沒有呼叫 AI
        msg.textContent = res.data.message + " ";
        var a = document.createElement("a"); a.href = res.data.url; a.textContent = "看已經做好的那張";
        msg.appendChild(a); setBusy(false); return;
      }
      if (res.ok) { location.href = res.data.url; return; }
      msg.textContent = B2.errMsg(res);
      setBusy(false);
    }, function () { if (!wait.stop()) return; msg.textContent = "網路不穩或等太久了，請再按一次。"; setBusy(false); });
  }
  if (autoBtn) autoBtn.addEventListener("click", function () { run(autoBtn, null); });
  unitBtns.forEach(function (b) { b.addEventListener("click", function () { run(b, b.dataset.unit); }); });
})();
