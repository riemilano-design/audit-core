# pairs.json の [lo, hi) 番目の組を取る。置き場は dl/<番号>/jp.zip・en.pdf(番号は 1 から)。
import sys, json, os, time, urllib.request
pairs, root, lo, hi = json.load(open(sys.argv[1]))["pairs"], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
tot = 0
for i in range(lo, min(hi, len(pairs))):
    p = pairs[i]; d = os.path.join(root, "%03d" % (i + 1)); os.makedirs(d, exist_ok=True)
    for num, ext, name in ((p["jp"]["zip"], "zip", "jp.zip"), (p["en"]["pdf"], "pdf", "en.pdf")):
        f = os.path.join(d, name)
        if os.path.exists(f) and os.path.getsize(f) > 0: tot += os.path.getsize(f); continue
        url = "https://www2.jpx.co.jp/disc/%s/%s.%s" % (p["code"] + "0", num, ext)
        with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=120) as r: b = r.read()
        if len(b) > 30_000_000: raise SystemExit("too big %d" % (i + 1))
        open(f, "wb").write(b); tot += len(b); time.sleep(1)
print("pairs", lo + 1, "-", min(hi, len(pairs)), "bytes", tot)
