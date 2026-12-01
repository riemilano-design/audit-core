# decks.json の「在る」会社を順に並べた [lo, hi) 番目の説明資料を取る。置き場は dl/<EP0 の組の番号>/deck.pdf。
import sys, json, os, time, urllib.request
R = [r for r in json.load(open(sys.argv[1])) if r["deck"]]; root, lo, hi = sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0 Safari/537.36"
tot = 0; big = []
for r in R[lo:hi]:
    d = os.path.join(root, "%03d" % r["n"]); os.makedirs(d, exist_ok=True); f = os.path.join(d, "deck.pdf")
    if os.path.exists(f) and os.path.getsize(f) > 0: tot += os.path.getsize(f); continue
    url = "https://www2.jpx.co.jp/disc/%s/%s.pdf" % (r["code"] + "0", r["deck"]["pdf"])
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=180) as q: b = q.read()
    if len(b) > 30_000_000: big.append(r["n"]); continue
    if b[:5] != b"%PDF-": raise SystemExit("not pdf %d" % r["n"])
    open(f, "wb").write(b); tot += len(b); time.sleep(1)
print("decks", lo + 1, "-", min(hi, len(R)), "bytes", tot, "too big", big, "nums", [r["n"] for r in R[lo:hi]])
