"""錯誤標籤 v0.1（展示草案）— 主幹維護，未經教師核定，不代表正式教材分類。（D8）"""
TAG_VERSION = "v0.1-draft"

ERROR_TAGS = (
    {"id": "SIGN_RULE", "label": "正負號規則錯誤", "description": "異號相加時結果符號判斷錯誤，或同號/異號規則混用"},
    {"id": "NUMBER_LINE_DIR", "label": "數線方向錯誤", "description": "加正數/負數時在數線上移動方向相反"},
    {"id": "ABS_VALUE", "label": "絕對值觀念錯誤", "description": "比較絕對值大小或取絕對值時出錯"},
    {"id": "OP_ORDER", "label": "運算順序錯誤", "description": "未依先乘除後加減或括號順序計算"},
    {"id": "SUB_AS_ADD_OPP", "label": "減法轉換錯誤", "description": "減去一個數未正確轉為加上其相反數"},
    {"id": "CARELESS", "label": "抄寫／計算失誤", "description": "觀念正確但抄錯數字或基本運算錯誤"},
)

ERROR_TAG_IDS: tuple[str, ...] = tuple(t["id"] for t in ERROR_TAGS)

# 空清單代表「錯因待判定」
UNDETERMINED_LABEL = "錯因待判定"
