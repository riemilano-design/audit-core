"""便 SD0: 有報のサステナビリティの数を 1 社あたり数える(封 SEAL.md §3)。

使い方: python3 -I count_sd0.py <zip の folder> <記録の json> <番号と提出者の対応の json(scratchpad)>
社の名・E の番号・値は記録に書かない。数だけ。
"""
import json
import re
import statistics
import sys
import unicodedata
import zipfile
from pathlib import Path

HC = re.compile(
    r"^jpcrp_cor:(.*(FemaleEmployeesInManagerialPositions|MaleEmployeesTakingChildcareLeave"
    r"|DifferencesInWagesBetweenMaleAndFemaleEmployees).*"
    r"|NumberOf(Male|Female)DirectorsAndOtherOfficers(Proposal)?"
    r"|RatioOfFemaleDirectorsAndOtherOfficers(Proposal)?)$"
)
GHG = re.compile(r"^jpcrp_cor:Gross.*GreenhouseGasEmissions.*$")
TB = "jpcrp_cor:DisclosureOfSustainabilityRelatedFinancialInformationTextBlock"

# 単位(NFKC の後の字)。千・万・百万の前置きは同じ単位の揺れとして数える。
GHG_UNIT = r"(?:t-?CO2e?|tCO2e?|トン)"
UNIT = (
    r"(?:" + GHG_UNIT + r"|%|人|名|件|時間|倍|kWh|MWh|GWh|GJ|百万円|千円|億円|円|m3|kl|t)"
)
NUM = re.compile(
    r"(?<![\d.,])(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?\s?(?:千|万|百万)?(" + UNIT + r")(?![A-Za-z])"
)
SCOPE = re.compile(r"連結|単体|当社|グループ|国内|海外|提出会社|子会社|単独")


def textblock(html: str):
    """TB の ix:nonNumeric の中身(入れ子を数えて閉じまで)。無ければ None。"""
    m = re.search(r'<ix:nonNumeric[^>]*name="' + re.escape(TB) + r'"[^>]*>', html)
    if not m:
        return None
    depth, i = 1, m.end()
    tag = re.compile(r"<(/?)ix:nonNumeric\b[^>]*?(/?)>")
    while depth:
        t = tag.search(html, i)
        if not t:
            return html[m.end():]
        if t.group(1):
            depth -= 1
        elif not t.group(2):
            depth += 1
        i = t.end()
    return html[m.end():t.start()]


def sentences(fragment: str):
    s = re.sub(r"(?i)<br\s*/?>|</(p|td|th|li|div|tr|h\d)>", "\n", fragment)
    s = re.sub(r"<[^>]+>", "", s)
    s = re.sub(r"&nbsp;|&#160;", " ", s)
    s = re.sub(r"&[a-z]+;|&#\d+;", "", s)
    s = unicodedata.normalize("NFKC", s)
    return [x for x in re.split(r"[。\n]", s) if x.strip()]


def one(zpath: Path):
    z = zipfile.ZipFile(zpath)
    htms = [n for n in z.namelist() if n.startswith("XBRL/PublicDoc/") and n.endswith("_ixbrl.htm")]
    hc = ghg = 0
    nums = ghg_nums = no_scope = 0
    tb_found = False
    for n in htms:
        h = z.read(n).decode("utf-8", "replace")
        for fm in re.finditer(r"<ix:nonFraction\b([^>]*)>", h):
            a = fm.group(1)
            nm = re.search(r'name="([^"]+)"', a)
            if not nm or 'xsi:nil="true"' in a:
                continue
            if HC.match(nm.group(1)):
                hc += 1
            elif GHG.match(nm.group(1)):
                ghg += 1
        frag = textblock(h)
        if frag is not None:
            tb_found = True
            for sen in sentences(frag):
                for nm in NUM.finditer(sen):
                    nums += 1
                    if re.fullmatch(GHG_UNIT, nm.group(1)):
                        ghg_nums += 1
                    if not SCOPE.search(sen):
                        no_scope += 1
    return dict(hc=hc, ghg=ghg, tb=tb_found, nums=nums, ghg_nums=ghg_nums, no_scope=no_scope)


def main(folder, out, mapping_out):
    pick = {}
    skipped = {"訂正": 0, "読めない": 0}
    for zp in sorted(Path(folder).glob("*.zip")):
        try:
            names = zipfile.ZipFile(zp).namelist()
        except Exception:
            skipped["読めない"] += 1
            continue
        hit = [n for n in names if re.search(r"jpcrp030000-asr-\d{3}_E\d{5}-\d{3}_\d{4}-\d{2}-\d{2}", n)]
        if not hit:
            continue
        m = re.search(r"jpcrp030000-asr-(\d{3})_(E\d{5})-\d{3}_(\d{4}-\d{2}-\d{2})", hit[0])
        if m.group(1) != "001":
            skipped["訂正"] += 1
            continue
        e, end = m.group(2), m.group(3)
        if e not in pick or pick[e][0] < end:
            pick[e] = (end, zp)
    rows, mapping = [], {}
    for i, (e, (end, zp)) in enumerate(sorted(pick.items()), 1):
        try:
            r = one(zp)
        except Exception:
            skipped["読めない"] += 1
            continue
        r["no"] = i
        r["period_end_year"] = end[:4]
        rows.append(r)
        mapping[i] = [e, zp.name]
    n = len(rows)
    med = lambda k: statistics.median([r[k] for r in rows]) if rows else None
    tot_nums = sum(r["nums"] for r in rows)
    summary = {
        "M1_社数": n,
        "除外": skipped,
        "M2_中央値": med("hc"),
        "M2_1つ以上の社": sum(r["hc"] > 0 for r in rows),
        "M3_GHGの札の社": sum(r["ghg"] > 0 for r in rows),
        "節が在る社": sum(r["tb"] for r in rows),
        "M4_中央値": med("nums"),
        "M5_GHGの単位の社": sum(r["ghg_nums"] > 0 for r in rows),
        "M6_範囲の字なし": [sum(r["no_scope"] for r in rows), tot_nums],
        "M7_中央値": statistics.median([r["hc"] + r["nums"] for r in rows]) if rows else None,
    }
    Path(out).write_text(json.dumps({"summary": summary, "rows": rows}, ensure_ascii=False, indent=1))
    Path(mapping_out).write_text(json.dumps(mapping, ensure_ascii=False, indent=1))
    print(json.dumps(summary, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main(*sys.argv[1:4])
