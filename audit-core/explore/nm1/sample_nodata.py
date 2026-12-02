"""便 NM1: 判定不能(根拠なし)から 20 を選ぶ(種 20261213)。選んだ 20 の分け(台帳に升が在るか)は司令塔が見た。
使い方: python3 -I sample_nodata.py <判定の json(元)>
"""
import json
import random
import sys

V = json.load(open(sys.argv[1]))
pool = [(n, v) for n, r in sorted(V.items()) for v in r["verdicts"] if v.get("why") == "根拠なし"]
for n, v in random.Random(20261213).sample(pool, 20):
    c = v["claim"]
    print(n, c.get("sentence"), c.get("kind"), c.get("fy"), c.get("span"), c.get("month"))
