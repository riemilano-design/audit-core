# 形 B の型を守った文か(封 §3。答えを見る前に書いた)
import re
PERIOD = r"(\d{4}年度(通期|上期|第3四半期累計|第[1-4]四半期)|\d{4}年\d{1,2}月末)"
TAIL = r"(の予想|の前年同期からの増減|の前年比|の構成比)?"
SENT = re.compile(r"^" + PERIOD + r"の.+?" + TAIL + r"は△?-?[\d,]+(\.\d+)?[^\s。0-9]{0,6}です。$")
def ok(text):
    return bool(SENT.match(re.sub(r"\s+", "", text)))
