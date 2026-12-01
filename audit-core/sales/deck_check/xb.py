# 短信の ZIP から ixbrl の数の fact を読む(名・context・値(円などの素の単位)・file の種類)。
import zipfile, re, html
def facts(zp):
    out = []
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if not n.endswith("ixbrl.htm"): continue
            b = z.read(n).decode("utf-8", "replace")
            kind = "sm" if "Summary" in n else "fs"
            for m in re.finditer(r"(?s)<ix:nonFraction\b([^>]*)>(.*?)</ix:nonFraction>", b):
                a = dict(re.findall(r'([\w:]+)="([^"]*)"', m.group(1)))
                t = re.sub(r"(?s)<[^>]+>", "", m.group(2)); t = html.unescape(t).replace(",", "").strip()
                if not re.match(r"^\d+(\.\d+)?$", t): continue
                v = float(t) * 10 ** int(a.get("scale", "0") or 0)
                if a.get("sign") == "-": v = -v
                out.append({"name": a.get("name", "").split(":")[-1], "ctx": a.get("contextRef", ""), "v": v, "scale": int(a.get("scale", "0") or 0), "dec": a.get("decimals", ""), "unit": a.get("unitRef", ""), "kind": kind, "f": re.sub(r"\d{4,}", "#", n.split("/")[-1])})
    return out
def norm_label(t):
    import unicodedata
    t = unicodedata.normalize("NFKC", t); t = re.sub(r"\s+", "", t)
    t = re.sub(r"[((][^))]*[))]", "", t)            # かっこ書きを落とす
    t = re.sub(r"^(?:[ⅠⅡⅢⅣⅤⅥⅦⅧⅨⅩIVX]+|\d+)[\.．、]", "", t)
    t = re.sub(r"[※*・:：]", "", t)
    return t
SM = {"NetSales": "売上高", "OperatingRevenues": "売上高", "Revenue": "売上高", "OperatingIncome": "営業利益", "OrdinaryIncome": "経常利益", "ProfitAttributableToOwnersOfParent": "純利益", "ProfitBeforeTax": "税引前利益", "TotalAssets": "総資産", "NetAssets": "純資産"}
def labeled(zp):
    """照らす相手: [(札, 期, 値, 出どころ)]。サマリーは決めた札、財務諸表は短信の行の頭の字。期は 当期・前期・予想・前期末・当期末。連結だけ。"""
    out = []
    with zipfile.ZipFile(zp) as z:
        for n in z.namelist():
            if not n.endswith("ixbrl.htm"): continue
            b = z.read(n).decode("utf-8", "replace"); sm = "Summary" in n
            for tr in re.finditer(r"(?s)<tr\b[^>]*>(.*?)</tr>", b):
                row = tr.group(1); ms = list(re.finditer(r"(?s)<ix:nonFraction\b([^>]*)>(.*?)</ix:nonFraction>", row))
                if not ms: continue
                lab = norm_label(html.unescape(re.sub(r"(?s)<[^>]+>", "", row[:ms[0].start()])))
                for m in ms:
                    a = dict(re.findall(r'([\w:]+)="([^"]*)"', m.group(1)))
                    if a.get("unitRef") != "JPY": continue
                    t = html.unescape(re.sub(r"(?s)<[^>]+>", "", m.group(2))).replace(",", "").strip()
                    if not re.match(r"^\d+(\.\d+)?$", t): continue
                    v = float(t) * 10 ** int(a.get("scale", "0") or 0)
                    if a.get("sign") == "-": v = -v
                    c = a.get("contextRef", ""); nm = a.get("name", "").split(":")[-1]
                    if "NonConsolidated" in c: continue
                    if sm:
                        k = SM.get(re.sub(r"(IFRS|US)$", "", nm))
                        if not k: continue
                        per = "予想" if ("Forecast" in c) else "当期" if c.startswith("CurrentAccumulated") or c.startswith("CurrentQuarter") else "前期" if c.startswith("PriorAccumulated") or c.startswith("PriorQuarter") else "前期末" if c.startswith("PriorYear") and "Instant" in c else None
                        if per == "当期" and "Instant" in c: per = "当期末"
                    else:
                        k = lab
                        per = "当期" if c.startswith("CurrentYTD") or c.startswith("CurrentAccumulated") or c.startswith("InterimDuration") else "前期" if c.startswith("PriorYTD") or c.startswith("PriorAccumulated") or c.startswith("Prior1Interim") or c.startswith("PriorInterim") else "当期末" if c.startswith("CurrentQuarterInstant") or c.startswith("InterimInstant") or c.startswith("CurrentAccumulatedQ2Instant") else "前期末" if c.startswith("Prior1YearInstant") or c.startswith("PriorYearInstant") else None
                        if "_" in c and not sm and not c.endswith("Member") and False: pass
                        if re.search(r"_(?!ConsolidatedMember)", c) and not c.endswith("_ConsolidatedMember"): continue   # 軸つき(株主資本の内訳など)は見ない
                    if k and per: out.append((k, per, v, "sm" if sm else "fs"))
    return out
