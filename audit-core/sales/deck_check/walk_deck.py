# 便 DK0(決算説明資料): EP0 の 150 組(pairs.json)の会社の上場会社情報のページを読み、同じ中間決算の日本語の説明資料の PDF を探す。ページを読むだけ。
import sys, json, re, html, time, datetime, collections, unicodedata, http.cookiejar, urllib.request, urllib.parse
src, out = sys.argv[1], sys.argv[2]
pairs = json.load(open(src))["pairs"]
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
op = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
def get(url, data=None):
    with op.open(urllib.request.Request(url, data=data, headers={"User-Agent": UA}), timeout=60) as r: return r.read().decode("utf-8", "replace")
get("https://www2.jpx.co.jp/tseHpFront/JJK020010Action.do?Show=Show")
D = lambda s: datetime.date(*map(int, s.split("/")))
N = lambda t: unicodedata.normalize("NFKC", t)
JA = lambda t: bool(re.search(r"[぀-ヿ一-鿿]", t))
KW = ("決算説明", "説明資料", "説明会資料", "決算補足", "補足説明", "補足資料", "決算概要", "決算ハイライト", "決算プレゼン")
deck_ok = lambda t: JA(t) and any(w in t for w in KW) and "訂正" not in t and "決算短信" not in t
def rows(page):
    for m in re.finditer(r"(?s)<tr[^>]*>(.*?)</tr>", page):
        row = m.group(1)
        cells = [re.sub(r"\s+", " ", html.unescape(re.sub(r"(?s)<[^>]+>", "", c))).strip() for c in re.findall(r"(?s)<td[^>]*>(.*?)</td>", row)]
        if len(cells) < 2 or not re.match(r"\d{4}/\d{2}/\d{2}$", cells[0]): continue
        pdf = re.findall(r"/disc/[0-9A-Z]+/(\d+)\.pdf", row)
        z = re.findall(r"'/[0-9A-Z]+/(\d+)\.zip'", row)
        yield {"d": cells[0], "t": N(cells[1]), "pdf": pdf[0] if pdf else None, "zip": z[0] if z else None}
R = []; why = collections.Counter()
for i, p in enumerate(pairs):
    body = urllib.parse.urlencode({"BaseJh": "BaseJh", "mgrCd": p["code"] + "0", "jjHisiFlg": "1", "lstDspPg": "1", "dspGs": "10", "souKnsu": "1", "sniMtGmnId": "JJK020010", "dspJnKbn": "0", "dspJnKmkNo": "0"}).encode()
    try: rs = list(rows(get("https://www2.jpx.co.jp/tseHpFront/JJK020030Action.do", body)))
    except Exception as e: rs = []; print("err", i + 1, type(e).__name__, flush=True)
    time.sleep(1)
    jd = D(p["jp"]["d"])
    c = sorted({r["pdf"]: r for r in rs if r["pdf"] and not r["zip"] and deck_ok(r["t"]) and 0 <= (D(r["d"]) - jd).days <= 14}.values(), key=lambda r: (D(r["d"]) - jd).days)
    if not rs: w = "ページが読めない"
    elif not c: w = "説明資料が 14 日以内に無い"
    elif len(c) > 1 and c[0]["d"] == c[1]["d"]: w = "候補が同じ日に 2 本以上"
    else: w = None
    why[w or "在る"] += 1
    R.append({"n": i + 1, "code": p["code"], "deck": c[0] if not w else None, "why": w, "lag": (D(c[0]["d"]) - jd).days if not w else None})
    if (i + 1) % 25 == 0: print(i + 1, dict(why), flush=True)
json.dump(R, open(out + "/decks.json", "w"), ensure_ascii=False, indent=1)
print("done", dict(why), "lag", dict(collections.Counter(r["lag"] for r in R if r["deck"])))
