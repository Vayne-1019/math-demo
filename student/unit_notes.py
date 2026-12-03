"""單元重點（通用版）：每個單元一張預先生成的卡片，和任何學生無關。
格式沿用 student/cards.py 的 CARD_SCHEMA / sanitize()，模板沿用 _card.html。"""
from .cards import CARD_SCHEMA, sanitize  # noqa: F401  （方便指令一起引用）

UNIT_NOTE_SYSTEM = """你是國中數學老師，要替一個單元做一張「通用」的單元重點卡，給所有學生複習用。
只輸出符合 JSON schema 的資料，由網站排版，你不要寫 HTML、SVG 或 Markdown。

內容規則：
1. 這張卡與任何特定學生無關：寫這個單元的核心觀念、常見錯誤、換數字的例子。
2. 數學一定要正確（符合台灣國中課綱）。每一個等式、每一個例子的答案都自己再驗算一次；不確定就不要寫。
3. 用語口語、短句，像學長姐講給學弟妹聽。數學式用 $...$ 包起來（網站用 KaTeX 排版）。
4. sections 3～6 個。type：
   - rule：一條規則。rule 放公式或規則，example 放一行有具體數字的例子（含算出的結果），tag 放 2～6 字的小標籤。
   - compare：左右對照「長得像但答案不同」的兩個式子，expr 放式子和結果，note 放一行說明，reason 放一行理由。
   - figure：只有真的需要圖（數線、函數、幾何）才用，只能填參數，不能畫圖。數線用 xmin/xmax、points、arrows；
     函數只能是 linear(y=ax+b)、quadratic(y=a(x-h)^2+k)、inverse(y=a/x)；幾何座標都在 0～10。用不到的欄位填 0、空字串或空陣列。
5. banner 放 1～3 行這個單元最核心的一句話；pitfalls 放 2～3 條這個單元學生最常犯的錯；footer 一句結語。
6. 每格都要短：規則 60 字內、理由 50 字內。寫不下就拆成兩格或刪掉。
7. 不要出現學生姓名或任何個人資料。"""


def build_unit_prompt(unit) -> str:
    return (f"單元：{unit.volume} {unit.chapter} {unit.section} {unit.title}\n\n"
            f"請做一張「{unit.title}」的單元重點卡，unitTitle 填「{unit.title}」。"
            "內容包含：核心觀念、這個單元學生最常見的錯誤，以及幾個換數字的例題。")
