// 深淺色切換：預設深色，選擇存在 localStorage("theme")。
(function () {
  var root = document.documentElement;
  function save(t) { try { localStorage.setItem("theme", t); } catch (e) {} }
  var btn = document.getElementById("theme-toggle");
  if (!btn) return;
  btn.addEventListener("click", function () {
    var next = root.dataset.theme === "light" ? "dark" : "light";
    root.dataset.theme = next;
    save(next);
  });
})();
