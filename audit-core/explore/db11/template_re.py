# 便 DB11 の型を守った文か(封 §2。答えを見る前に書いた。便 DB10 の物の増減の言葉を替えた)
import re
PERIOD = r"(\d{4}年度(通期|上期|第3四半期累計|第[1-4]四半期)|\d{4}年\d{1,2}月末)"
TAIL = r"(の予想|の増減|の前年比|の構成比)?"
SENT = re.compile(r"^" + PERIOD + r"の.+?" + TAIL + r"は△?-?[\d,]+(\.\d+)?[^\s。0-9]{0,6}です。$")
def ok(text):
    return bool(SENT.match(re.sub(r"\s+", "", text)))
