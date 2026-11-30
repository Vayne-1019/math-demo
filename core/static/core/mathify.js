/* 題目純文字 → 數學片段包成 $…$ 交給 KaTeX。全站共用；class="mq" 的元素會自動轉換（含 htmx 換進來的內容）。 */
(function () {
  function esc(s) { var d = document.createElement("div"); d.textContent = s == null ? "" : String(s); return d.innerHTML; }
  window.mathify = function (text) {
    var t = text == null ? "" : String(text);
    if (t.indexOf("$") >= 0) return esc(t);
    t = t.replace(/[０-９Ａ-Ｚａ-ｚ＋＝－（）／＜＞]/g, function (c) {
      return String.fromCharCode(c.charCodeAt(0) - 0xFEE0);
    }).replace(/[−–]/g, "-").replace(/[⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ]+/g, function (r) { return "^{" + r.replace(/./g, function (c) { return "0123456789+-=()ni".charAt("⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁼⁽⁾ⁿⁱ".indexOf(c)); }) + "}"; })
      .replace(/[₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₓ]+/g, function (r) { return "_{" + r.replace(/./g, function (c) { return "0123456789+-=()aex".charAt("₀₁₂₃₄₅₆₇₈₉₊₋₌₍₎ₐₑₓ".indexOf(c)); }) + "}"; });
    var out = "", re = /[A-Za-z0-9+\-=()^_{}×÷*\/.<>≤≥√π ,]+/g, last = 0, m;
    while ((m = re.exec(t))) {
      var raw = m[0], core = raw.replace(/^[\s,.]+|[\s,.]+$/g, "");
      if (!/[A-Za-z0-9]/.test(core)) continue;
      var start = m.index + raw.indexOf(core);
      out += esc(t.slice(last, start));
      var tex = core.replace(/×|\*/g, "\\times ").replace(/÷/g, "\\div ").replace(/≤/g, "\\le ").replace(/≥/g, "\\ge ")
        .replace(/π/g, "\\pi ").replace(/√(\d+|[A-Za-z])/g, "\\sqrt{$1}");
      out += "$" + esc(tex) + "$";
      last = start + core.length;
    }
    return out + esc(t.slice(last));
  };


  function apply(root) {
    var els = (root || document).querySelectorAll(".mq:not([data-mq])");
    for (var i = 0; i < els.length; i++) {
      var el = els[i];
      el.setAttribute("data-mq", "1");
      el.innerHTML = window.mathify(el.textContent);
      if (window.renderMathInElement) renderMathInElement(el, { delimiters: [{ left: "$", right: "$", display: false }] });
    }
  }
  window.addEventListener("load", function () { apply(); });
  document.addEventListener("htmx:afterSettle", function (e) { apply(e.target); });
})();
