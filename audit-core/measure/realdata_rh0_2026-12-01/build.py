# -*- coding: utf-8 -*-
"""便 RH0 の素材と正解(封 docs/REALDATA_RH0_SEAL_2026-12-01.md §2)。

使い方: python3 -I build.py <audit-core の folder> <選びの json(select.py の出力)> <RH0 の根>
<RH0 の根>/co{61..72}/期1/(有報_NN の CSV・txt)と co{n}/正解/(正解.json・罠.json・期.json・使わない.json・文の中.json・他の読み.json)を書く。
RD0 の build_rd0.py(explore_copy/rd0 の写し。字を変えていない)の convert・value・ITEMS・PRIOR・NONCON を使い、
main の 1 社分の手順を、決算短信を外して書き直した物。RD2 の build_rd2.py の、減価償却費の代わりの要素の規則を足す。
zip は信頼しない data: 読むだけで、中の物は走らせない。engine は load_instance を読むだけに使う。
"""
import io
import json
import os
import sys
import zipfile

AC, PICK, ROOT = sys.argv[1], sys.argv[2], sys.argv[3]
HERE = os.path.dirname(os.path.abspath(__file__))
sys.argv = ["", AC, ROOT]
sys.path.insert(0, os.path.join(HERE, "explore_copy", "rd0"))
import build_rd0 as B  # noqa: E402

ALT = "DepreciationAndOtherAmortizationOpeCF"  # RD2 の build_rd2.py と同じ


def one(num, path):
    co = os.path.join(ROOT, "co" + num)
    src, gold_dir = os.path.join(co, "期1"), os.path.join(co, "正解")
    os.makedirs(src, exist_ok=True)
    os.makedirs(gold_dir, exist_ok=True)
    yb = open(path, "rb").read()
    files = 0
    z = zipfile.ZipFile(io.BytesIO(yb))
    k = 0
    for n in sorted(z.namelist()):
        if not (n.endswith(".htm") and n.startswith("XBRL/PublicDoc/")):
            continue
        k += 1
        base = os.path.join(src, "%s_%02d" % ("有報", k))
        files += len(B.convert(z.read(n).decode("utf-8", "ignore"), base + ".csv", base + ".txt"))
    inst = B.load_instance(yb)
    facts, contexts = inst["facts"], inst["contexts"]
    cons = any(f["context"] == "CurrentYearDuration" and f["name"].split(":")[-1] == "NetSales" for f in facts) \
        or any(f["context"] == "CurrentYearInstant" and f["name"].split(":")[-1] == "Assets" for f in facts)
    suf = "" if cons else B.NONCON
    gold, other, decide = {}, {}, []
    for item, local, ctx in B.ITEMS:
        if local is None:
            local = "ProfitLossAttributableToOwnersOfParent" if cons else "ProfitLoss"
            if cons:
                a, b = B.value(facts, contexts, local, ctx), B.value(facts, contexts, "ProfitLoss", ctx)
                if a is not None and b is not None and a != b:
                    decide.append({"項目": item, "読み": [{"値": a, "説明": "親会社株主に帰属する当期純利益"},
                                                          {"値": b, "説明": "当期純利益"}]})
        c = ctx + suf
        if local == "NumberOfEmployees" and not cons:
            c = ctx if B.value(facts, contexts, local, ctx) is not None else ctx + B.NONCON
        gold[item] = B.value(facts, contexts, local, c)
        if item == "減価償却費_当期" and gold[item] is None:  # RD2 の規則
            gold[item] = B.value(facts, contexts, ALT, "CurrentYearDuration" + suf)
        alts = []
        if cons:
            v = B.value(facts, contexts, local, ctx + B.NONCON)
            if v is not None:
                alts.append(v)
        v = B.value(facts, contexts, local, B.PRIOR[ctx] + suf)
        if v is not None:
            alts.append(v)
        other[item] = sorted({x for x in alts if x != gold[item]})
    gold.update({"売上総利益_当期": None, "借入の残高の合計_当期末": None, "人件費_当期": None, "月次の売上高_当期": None})
    dur = contexts.get("CurrentYearDuration") or contexts.get("CurrentYearDuration" + B.NONCON) or {}

    def w(name, obj):
        with open(os.path.join(gold_dir, name), "w", encoding="utf-8") as fo:
            json.dump(obj, fo, ensure_ascii=False, indent=1)
    w("正解.json", {"期1": gold})
    w("期.json", {"当期の始まり": dur.get("start"), "当期の終わり": dur.get("end")})
    w("罠.json", {"無い": [k for k, _, _ in B.ITEMS if gold[k] is None], "罠": [], "決め": decide})
    w("使わない.json", [])
    w("文の中.json", [])
    w("他の読み.json", other)
    print(num, "file", files, "連結" if cons else "単体", "無い", sum(gold[k] is None for k, _, _ in B.ITEMS), "決め", len(decide))


def main():
    for r in json.load(open(PICK, encoding="utf-8"))["選び"]:
        one(r["番号"], r["path"])


if __name__ == "__main__":
    main()
