"""便 NM3: 正解の確かめに使う主張を選ぶ(見出しから受け継いだ・区分を不明にした主張は全部、残りから 15、種 20261216)。
python3 -I truth_sample.py <正解の json> <目録の json>"""
import json
import random
import sys
from pathlib import Path

T = json.loads(Path(sys.argv[1]).read_text())["claims"]
inv = {x["id"]: x for x in json.loads(Path(sys.argv[2]).read_text())["lines"]}
must = [i for i, c in enumerate(T) if c.get("segment_from") == "見出し" or c.get("segment") == "unreadable"]
rest = [i for i in range(len(T)) if i not in must]
samp = sorted(random.Random(20261216).sample(rest, min(15, len(rest))))
for i in must + samp:
    c = T[i]
    ln = inv.get(c["line"], {})
    print("M" if i in must else "S", i, "p", ln.get("page"), "L", c["line"], c["quote"], c["unit"], c["kind"], c["fy"], c["span"], c["month"], c["base"],
          c["segment"], c["segment_from"], "|", c.get("item"), "|", ln.get("text", "")[:40])
