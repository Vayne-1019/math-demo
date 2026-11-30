"""產生四種設計方案的靜態樣稿：python gen.py → A～D.html 與 index.html。"""
BODY = """
<header class="top"><a class="brand">錯題本</a><nav><a class="on">錯題本</a><a>新增錯題</a><a>錯誤觀念歷史</a></nav><span class="who">王小明 <button>登出</button></span></header>
<main>
<section class="problem">
  <div class="meta">整數的加減　<span class="tag">正負號規則錯誤</span></div>
  <h1 class="q">計算 −3 ＋ 5</h1>
  <p class="wrong">你當時寫：<s>−8</s></p>
</section>
<section class="ai">
  <h2>問問 AI 小幫手 <span class="pill">模擬模式</span></h2>
  <div class="chips"><button>看不懂題目</button><button class="on">符號判斷</button><button>數線方向</button><button>計算</button></div>
  <div class="msg me">請給我提示</div>
  <div class="msg bot">先想想：<mark>−3 和 5 的符號一樣嗎？</mark>符號不同時，結果的符號要看誰的絕對值比較大。</div>
  <textarea placeholder="想問什麼？"></textarea>
  <div class="row"><button class="primary">給我提示</button><button>看詳解</button><button>追問</button></div>
</section>
<section class="check">
  <h2>同類題檢核</h2>
  <p class="q2">計算 −4 ＋ 7</p>
  <div class="answer"><span>答案</span><b>3</b></div>
  <div class="answer"><span>說明</span><b>異號相加，用大的絕對值減小的，取 7 的符號</b></div>
  <div class="result"><span class="stamp">通過</span><p>很好！異號相加時，結果符號跟著絕對值大的數。<br><small>已保存・提示後完成</small></p></div>
</section>
</main>
"""
KAI = '"DFKai-SB","BiauKai","標楷體","Microsoft JhengHei",serif'
BASE = """*{box-sizing:border-box}body{margin:0}button{font:inherit;cursor:pointer}textarea{font:inherit;width:100%;min-height:70px}
.top{display:flex;align-items:center;gap:20px;flex-wrap:wrap}.top nav{display:flex;gap:4px;flex:1}.top nav a{padding:6px 12px;cursor:pointer}
main{max-width:760px;margin:0 auto}.row,.chips{display:flex;gap:8px;flex-wrap:wrap}.msg{max-width:85%}.msg.me{margin-left:auto;width:fit-content}
.answer{display:flex;gap:12px}.answer span{min-width:3em}.result{display:flex;gap:18px;align-items:center}.result p{margin:0}
"""
V = {
    "A": ("課本", "像台灣國中課本：白底、一個課本藍、章節色塊。內文微軟正黑，題目用標楷。冷靜清楚，最不花俏。", """
body{background:#fff;color:#1f2933;font-family:"Microsoft JhengHei","PingFang TC",sans-serif;line-height:1.75}
.top{padding:12px 32px;border-bottom:1px solid #e3e8ee}.brand{font-weight:700;font-size:20px;color:#0a5fae;letter-spacing:.1em}
.top nav a{color:#52606d;border-radius:6px}.top nav a.on{background:#e8f1fb;color:#0a5fae;font-weight:700}
button{background:#fff;border:1px solid #cbd2d9;border-radius:6px;padding:6px 14px;color:#1f2933}
main{padding:32px 24px}section{padding:24px 0;border-bottom:1px solid #e3e8ee}
.problem{border-left:8px solid #0a5fae;padding-left:24px;border-bottom:0;background:linear-gradient(90deg,#f2f7fc,transparent)}
.meta{color:#52606d;font-size:14px}.tag{background:#fde8e4;color:#b3261e;padding:2px 10px;border-radius:999px;font-size:13px}
.q,.q2{font-family:KAI;font-size:40px;margin:8px 0;font-weight:400}.q2{font-size:28px}
.wrong{color:#52606d}.wrong s{color:#b3261e}
h2{font-size:20px;color:#0a5fae}.pill{font-size:12px;border:1px solid #cbd2d9;color:#52606d;padding:2px 8px;border-radius:999px;font-weight:400}
.chips button{border-radius:999px;font-size:14px}.chips .on{border-color:#0a5fae;color:#0a5fae;background:#e8f1fb}
.msg{margin:12px 0;padding:12px 16px;border-radius:12px;background:#f5f7fa}.msg.me{background:#0a5fae;color:#fff}
mark{background:none;color:#0a5fae;font-weight:700}textarea{border:1px solid #cbd2d9;border-radius:8px;padding:10px;margin:8px 0}
button.primary{background:#0a5fae;color:#fff;border-color:#0a5fae}
.answer{padding:8px 0;border-bottom:1px dashed #e3e8ee}.answer span{color:#52606d}
.result{margin-top:16px;background:#eef8f1;padding:16px;border-radius:10px}.stamp{background:#1f7a45;color:#fff;font-weight:700;padding:8px 16px;border-radius:8px;font-size:20px}
small{color:#52606d}
"""),
    "B": ("夜讀", "深夜書桌：近黑的藍灰底、檯燈琥珀色重點，題目大字標楷置中。專心安靜，晚上寫作業不刺眼。", """
body{background:#191c22;color:#e6e1d6;font-family:"Microsoft JhengHei",sans-serif;line-height:1.8;
 background-image:radial-gradient(ellipse 70% 40% at 50% 0,rgba(255,190,92,.13),transparent)}
.top{padding:16px 32px}.brand{font-family:KAI;font-size:22px;color:#f3b75b}
.top nav a{color:#8c8a85}.top nav a.on{color:#e6e1d6;border-bottom:2px solid #f3b75b}
button{background:transparent;border:1px solid #3a3f4a;color:#e6e1d6;border-radius:999px;padding:6px 16px}
main{padding:24px}.problem{text-align:center;padding:48px 0 40px}
.meta{color:#8c8a85;font-size:14px}.tag{color:#f08c74;margin-left:6px}
.q{font-family:KAI;font-weight:400;font-size:56px;margin:12px 0;color:#fff6e6}.wrong s{color:#f08c74}.wrong{color:#8c8a85}
section.ai,section.check{background:#20242c;border:1px solid #2c313b;border-radius:16px;padding:24px;margin:20px 0}
h2{font-size:18px;font-weight:600;margin-top:0}.pill{font-size:12px;color:#8c8a85;border:1px solid #3a3f4a;border-radius:999px;padding:2px 8px;font-weight:400}
.chips .on{border-color:#f3b75b;color:#f3b75b}.msg{margin:14px 0;padding:12px 16px;border-radius:14px;background:#272c35}
.msg.me{background:#f3b75b;color:#191c22}mark{background:none;color:#f3b75b}
textarea{background:#191c22;color:#e6e1d6;border:1px solid #3a3f4a;border-radius:12px;padding:12px;margin:8px 0}
button.primary{background:#f3b75b;color:#191c22;border-color:#f3b75b;font-weight:700}
.q2{font-family:KAI;font-size:30px;margin:4px 0 12px}.answer{padding:6px 0}.answer span{color:#8c8a85}
.result{margin-top:16px;border-top:1px solid #2c313b;padding-top:16px}.stamp{color:#9fdcb0;border:2px solid #9fdcb0;border-radius:50%;width:72px;height:72px;display:grid;place-items:center;font-family:KAI;font-size:20px;flex:none}
small{color:#8c8a85}
"""),
    "C": ("螢光筆筆記", "像自己整理的筆記：白紙、重點用黃色螢光筆劃、錯的地方用紅筆。標楷體手寫感，親切但不幼稚。", """
body{background:#fbfbf8;color:#22252b;font-family:KAI;line-height:1.9;font-size:17px}
.top{padding:14px 32px;border-bottom:2px solid #22252b}.brand{font-size:24px;font-weight:700;background:linear-gradient(transparent 55%,#ffe45c 55%)}
.top nav a{color:#666}.top nav a.on{color:#22252b;background:linear-gradient(transparent 60%,#bfe9ff 60%)}
button{background:#fff;border:1.5px solid #22252b;border-radius:4px;padding:5px 14px;color:#22252b}
main{padding:28px 24px}section{margin:0 0 36px}
.meta{font-size:15px;color:#666}.tag{color:#d0312d;border-bottom:2px solid #d0312d}
.q{font-size:46px;margin:6px 0;font-weight:700}.wrong{font-size:18px}.wrong s{color:#d0312d;text-decoration-thickness:3px}
h2{font-size:24px;display:inline-block;background:linear-gradient(transparent 60%,#ffe45c 60%);margin:0 0 12px}
.pill{font-size:13px;font-family:"Microsoft JhengHei";border:1px dashed #999;padding:1px 8px;color:#666;vertical-align:middle;background:#fff}
.chips button{font-size:15px;border-radius:999px;border-width:1px}.chips .on{background:#bfe9ff}
.msg{margin:12px 0;padding:6px 0 6px 16px;border-left:3px solid #ccc}.msg.me{border:0;text-align:right;color:#666;padding:0}
mark{background:linear-gradient(transparent 50%,#ffe45c 50%);color:inherit}
textarea{border:0;border-bottom:1.5px solid #22252b;background:transparent;padding:6px 0;margin:8px 0}
button.primary{background:#22252b;color:#fff}
.q2{font-size:30px;margin:0 0 8px}.answer span{color:#666}
.result{margin-top:16px}.stamp{color:#d0312d;border:3px solid #d0312d;border-radius:50%;padding:8px 14px;font-size:24px;font-weight:700;transform:rotate(-10deg);flex:none}
small{font-family:"Microsoft JhengHei";color:#666}
"""),
    "D": ("聯絡簿 v2", "台灣意象收斂版：深藍頁首、米白格線紙只用在題目區，老師的朱紅印章只出現在「通過」。其他地方保持乾淨。", """
body{background:#eef1ec;color:#22313f;font-family:"Microsoft JhengHei",sans-serif;line-height:1.8}
.top{padding:12px 32px;background:#22313f;color:#fff}.brand{font-family:KAI;font-size:22px;color:#fff;letter-spacing:.15em}
.top nav a{color:#b8c4cf}.top nav a.on{color:#fff;border-bottom:2px solid #c9362b}
.who button{color:#fff;border-color:#55677a;background:transparent}
button{background:#fff;border:1px solid #b9c4bd;border-radius:6px;padding:6px 14px;color:#22313f}
main{padding:28px 24px}section{background:#fff;border-radius:10px;padding:22px 26px;margin:0 0 18px;box-shadow:0 1px 0 #d6ddd5}
.problem{background-color:#fffdf6;background-image:linear-gradient(#e1ecdf 1px,transparent 1px);background-size:100% 34px;border:1px solid #d9e4d6}
.meta{font-size:14px;color:#5d6d7a}.tag{border:1px solid #c9362b;color:#c9362b;border-radius:4px;padding:0 6px;font-size:13px}
.q{font-family:KAI;font-size:42px;font-weight:400;margin:4px 0}.wrong s{color:#c9362b}
h2{font-size:19px;margin-top:0}.pill{font-size:12px;color:#5d6d7a;border:1px solid #b9c4bd;border-radius:4px;padding:1px 6px;font-weight:400}
.chips .on{background:#22313f;color:#fff;border-color:#22313f}.msg{margin:12px 0;padding:10px 14px;border-radius:8px;background:#f1f4f0}
.msg.me{background:#e4ebf2}mark{background:#fff2b3}
textarea{border:1px solid #b9c4bd;border-radius:6px;padding:10px;margin:8px 0}button.primary{background:#22313f;color:#fff;border-color:#22313f}
.q2{font-family:KAI;font-size:28px;margin:0 0 8px}.answer span{color:#5d6d7a}
.result{margin-top:16px}.stamp{color:#c9362b;border:3px double #c9362b;padding:4px 10px;font-family:KAI;font-size:24px;font-weight:700;transform:rotate(-8deg);flex:none;letter-spacing:.2em}
small{color:#5d6d7a}
"""),
}
for k, (name, desc, css) in V.items():
    css = css.replace("KAI", KAI)
    with open(f"{k}.html", "w", encoding="utf8") as f:
        f.write(f'<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
                f"<title>{k} {name}</title><style>{BASE}{css}</style><body>{BODY}</body></html>")
cards = "".join(f'<li><a href="{k}.html"><b>{k}　{n}</b></a><p>{d}</p><iframe src="{k}.html" loading="lazy"></iframe></li>'
                for k, (n, d, _) in V.items())
with open("index.html", "w", encoding="utf8") as f:
    f.write('<!doctype html><html lang="zh-Hant"><meta charset="utf-8"><title>錯題本 設計方案</title><style>'
            'body{font-family:"Microsoft JhengHei",sans-serif;margin:24px;background:#f4f4f4;color:#222}'
            "ul{list-style:none;padding:0;display:grid;grid-template-columns:repeat(auto-fit,minmax(420px,1fr));gap:24px}"
            "li{background:#fff;padding:16px;border-radius:10px}a{color:#222;font-size:20px}"
            "iframe{width:100%;height:620px;border:1px solid #ddd;border-radius:6px}</style>"
            "<h1>錯題本・四種設計方案</h1><p>同一個「錯題詳情」畫面，四種風格。點標題可開大頁看。</p><ul>" + cards + "</ul>")
