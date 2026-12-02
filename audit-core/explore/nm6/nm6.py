"""便 NM6: 節を見つける段を、A(便 NM5 の目次の規則)と B(API の席)が合意した時だけ自動で通す方式で測る。

使い方(素材は信頼しないので python3 -I):
    python3 -I nm6.py estimate <目録の dir> [...]                              0 USD。指示文の字数と保守的な見積り
    python3 -I nm6.py b <目録の dir> <答えの dir> <model> <費用の json>        有料。文書ごとに 1 回(読めなければもう 1 回)
    python3 -I nm6.py judge <目録の dir> <正解の dir> <A の節の dir> <S1> <S2> <S3> <H1> <記録の json>
                                                                               0 USD。合意の方式・揺れ・正しさを数える

鍵は環境変数 ANTHROPIC_API_KEY だけから読む。値は印字・記録・例外の文に通さない。
"""
import json
import re
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nm4"))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "nm5"))
import nm4  # noqa: E402  便 NM4 の凍らせた規則
import nm5  # noqa: E402  便 NM5 の凍らせた規則(A)

API_URL = "https://api.anthropic.com/v1/messages"
API_VERSION = "2023-06-01"
KEY_ENV = "ANTHROPIC_API_KEY"
TIMEOUT_SEC = 300
MAX_TOKENS = 1000
THINKING = {"claude-sonnet-5-5": {"type": "between_tools"}, "claude-haiku-5-5": {"type": "disabled"}}
# 2026-12-02 の公式の料金表(USD / 100 万 token)。haiku は 10 万 token を超える指示文で段が上がる
PRICE = {"claude-sonnet-5-5": [(None, 2.0, 10.0)], "claude-haiku-5-5": [(100000, 0.10, 0.50), (None, 0.50, 2.50)]}
COST_CAP_USD = 5.0
MAX_ANSWER_ATTEMPTS = 2
STOP_HTTP = (400, 401, 403)
RETRY_HTTP = (429, 500, 502, 503, 529)

HERE = Path(__file__).resolve().parent


def template():
    t = (HERE / "PROMPT_B.md").read_text()
    m = re.search(r"```\n(.*?)\n```", t, re.S)
    return m.group(1)


def inventory_text(lines):
    return "\n".join(f"{x['id']}|{x['page']}|{round(x['x0'])}|{round(x['y0'])}|{x['size']:.1f}|{int(bool(x.get('bold')))}|{x['text']}"
                     for x in lines)


def prompt_for(invfile):
    lines = json.loads(Path(invfile).read_text())["lines"]
    return template().replace("{INVENTORY}", inventory_text(lines))


def price(model, tin, tout):
    for lim, pi, po in PRICE[model]:
        if lim is None or tin <= lim:
            return (tin * pi + tout * po) / 1e6
    raise ValueError(model)


def estimate_usd(model, prompt):
    """保守的な見積り: 字数を token と見なし、出力は max_tokens まで出たと見る。"""
    return price(model, len(prompt), MAX_TOKENS)


def estimate(*dirs):
    tot = 0
    for d in dirs:
        for f in sorted(Path(d).glob("*.json")):
            p = prompt_for(f)
            e = estimate_usd("claude-sonnet-5-5", p)
            tot += e
            print(f"{Path(d).name}/{f.stem} 字数 {len(p)} sonnet 1 回の見積り {e:.4f} USD")
    print(f"合計(sonnet 1 回ずつ) {tot:.4f} USD")


def call_api(prompt, model, key):
    body = json.dumps({"model": model, "max_tokens": MAX_TOKENS, "thinking": THINKING[model],
                       "messages": [{"role": "user", "content": prompt}]}).encode()
    req = urllib.request.Request(API_URL, data=body, method="POST",
                                 headers={"content-type": "application/json", "x-api-key": key, "anthropic-version": API_VERSION})
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SEC) as r:
            return r.status, json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read().decode()).get("error", {}).get("type", "")
        except Exception:  # noqa: BLE001
            msg = ""
        return e.code, {"error": msg}
    except Exception as e:  # noqa: BLE001
        return None, {"error": type(e).__name__}


def parse_answer(body):
    text = "".join(b.get("text", "") for b in body.get("content", []) if b.get("type") == "text")
    for m in re.finditer(r"\{[^{}]*\}", text):
        try:
            a = json.loads(m.group(0))
        except ValueError:
            continue
        if a.get("status") in ("在る", "節なし") and (a["status"] == "節なし" or (isinstance(a.get("start"), int) and isinstance(a.get("end"), int))):
            return a, len(text)
    return None, len(text)


def spent(ledger):
    return sum(c["usd"] for c in ledger)


def run_b(invdir, outdir, model, costfile):
    import os
    key = os.environ.get(KEY_ENV, "")
    if not key:
        sys.exit("鍵が無い")
    outdir = Path(outdir)
    outdir.mkdir(parents=True, exist_ok=True)
    costfile = Path(costfile)
    ledger = json.loads(costfile.read_text()) if costfile.exists() else []
    todo = [f for f in sorted(Path(invdir).glob("*.json")) if not (outdir / f.name).exists()]
    est_all = sum(estimate_usd(model, prompt_for(f)) for f in todo)
    print(f"使った額 {spent(ledger):.4f} + 残り {len(todo)} 本の見積り {est_all:.4f} = {spent(ledger) + est_all:.4f} USD(上限 {COST_CAP_USD})")
    if spent(ledger) + est_all > COST_CAP_USD:
        sys.exit("上限を超える見積り。1 回も呼ばない")
    for f in todo:
        p = prompt_for(f)
        ans = None
        for att in range(1, MAX_ANSWER_ATTEMPTS + 1):
            est = estimate_usd(model, p)
            if spent(ledger) + est > COST_CAP_USD:
                costfile.write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
                sys.exit(f"上限に届く({f.stem} の前)")
            for tr in range(4):
                t0 = time.time()
                status, body = call_api(p, model, key)
                if status in RETRY_HTTP or status is None:
                    ledger.append(dict(doc=f.stem, model=model, attempt=att, http=status, tin=None, tout=None,
                                       usd=0.0 if status in RETRY_HTTP else est, note="やり直し" + str(body.get("error", ""))))
                    time.sleep(20 * (tr + 1))
                    continue
                break
            if status in STOP_HTTP or status != 200:
                ledger.append(dict(doc=f.stem, model=model, attempt=att, http=status, tin=None, tout=None, usd=0.0, note=str(body.get("error", ""))))
                costfile.write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
                sys.exit(f"HTTP {status} で止める")
            u = body.get("usage", {})
            tin, tout = u.get("input_tokens", 0), u.get("output_tokens", 0)
            a, nchar = parse_answer(body)
            ledger.append(dict(doc=f.stem, model=model, attempt=att, http=status, tin=tin, tout=tout, usd=round(price(model, tin, tout), 6),
                               stop=body.get("stop_reason"), chars=nchar, readable=a is not None, sec=round(time.time() - t0, 1)))
            costfile.write_text(json.dumps(ledger, ensure_ascii=False, indent=1))
            if a is not None:
                ans = a
                break
        if ans is None:
            ans = dict(status="読めない", start=None, end=None, check=True, note="2 回とも答えが読めない")
        (outdir / f.name).write_text(json.dumps(ans, ensure_ascii=False))
        print(f.stem, ans.get("status"), ans.get("start"), ans.get("end"), ans.get("check"), f"累計 {spent(ledger):.4f} USD")


# ---- 数える(0 USD)

def headish_inv(x):
    t = nm4.compact(x["text"])
    return bool(re.fullmatch(r"\d{1,3}|[-‐－―]?\s*\d{1,3}\s*[-‐－―]?", t) or (len(t) < 40 and nm4.head_class(t)))


def same_inv(a, b, inv):
    """目録の字だけで同じか(製品の合意の判定)。"""
    if a is None or b is None or a.get("status") == "読めない" or b.get("status") == "読めない":
        return False
    if a["status"] != b["status"]:
        return False
    if a["status"] == "節なし":
        return True

    def eq(x, y):
        return all(headish_inv(inv[i]) for i in range(min(x, y), max(x, y)))
    return eq(a["start"], b["start"]) and eq(a["end"], b["end"])


def correct(sec, truth):
    """正解と同じか(便 NM4 の封の追記 2: 間に見出しの行しか無ければ同じ。正解の種類で見る。正解の節の外の行は目録の字で)。"""
    ts = truth["section"]
    if sec is None or sec.get("status") == "読めない":
        return False
    if ts.get("status") == "節なし" or ts.get("start") is None:
        return sec["status"] == "節なし"
    if sec["status"] == "節なし":
        return False
    TL = {x["id"]: x["kind"] for x in truth["lines"]}

    def eq2(x, y):
        lo, hi = min(x, y), max(x, y)
        for i in range(lo, hi):
            if i in TL:
                if TL[i] not in ("見出し", "飾り"):
                    return False
            elif not headish_inv(INV[i]):
                return False
        return True
    return eq2(sec["start"], ts["start"]) and eq2(sec["end"], ts["end"])


INV = None


def h_pass(a, b, inv, need_toc=True):
    if need_toc and (a.get("method") != "目次" or a.get("check")):
        return False
    if b is None or b.get("status") == "読めない" or b.get("check"):
        return False
    return same_inv(a, b, inv)


def judge(invdir, truthdir, adir, s1, s2, s3, h1, out):
    global INV
    rows = {}
    for f in sorted(Path(truthdir).glob("*.json")):
        n = f.stem
        INV = json.loads((Path(invdir) / f.name).read_text())["lines"]
        T = json.loads(f.read_text())
        tocp = nm4.toc_pages(INV)
        L = lambda d: json.loads((Path(d) / f.name).read_text()) if (Path(d) / f.name).exists() else None  # noqa: E731
        A, S = L(adir), [L(s1), L(s2), L(s3)]
        H1 = L(h1)
        r = dict(目次=bool(tocp), 正解=T["section"].get("status", "在る") if T["section"].get("start") is not None else "節なし",
                 A=[A["status"], A.get("start"), A.get("end"), A.get("method"), bool(A.get("check"))],
                 S=[[s["status"], s.get("start"), s.get("end"), bool(s.get("check"))] if s else None for s in S],
                 H1=[H1["status"], H1.get("start"), H1.get("end"), bool(H1.get("check"))] if H1 else None)
        r["A正しい"] = correct(A, T)
        r["S正しい"] = [correct(s, T) for s in S]
        r["H1正しい"] = correct(H1, T)
        r["AとS1が同じ"] = same_inv(A, S[0], INV)
        r["同じ誤り"] = r["AとS1が同じ"] and not r["A正しい"]
        r["H"] = h_pass(A, S[0], INV)
        r["H・S2"] = h_pass(A, S[1], INV)
        r["H・S3"] = h_pass(A, S[2], INV)
        r["H′"] = h_pass(A, S[0], INV, need_toc=False)
        r["Bだけ"] = bool(S[0]) and S[0].get("status") != "読めない" and not S[0].get("check")
        r["Aだけ"] = A.get("method") == "目次" and not A.get("check")
        r["S全部同じ"] = all(S) and same_inv(S[0], S[1], INV) and same_inv(S[0], S[2], INV)
        r["H1とS1が同じ"] = same_inv(H1, S[0], INV)
        rows[n] = r

    def agg(names):
        R = [rows[k] for k in names]
        g = lambda key: sum(1 for x in R if x[key])  # noqa: E731
        res = dict(文書=len(R))
        for k in ["H", "H′", "Bだけ", "Aだけ"]:
            ok = "S正しい" if k in ("H", "H′", "Bだけ") else "A正しい"
            passed = [x for x in R if x[k]]
            wrong = [x for x in passed if not (x[ok][0] if isinstance(x[ok], list) else x[ok])]
            res[k] = dict(通した=len(passed), 誤通過=len(wrong), 要確認=len(R) - len(passed))
        res["A正しい"] = g("A正しい")
        res["S1正しい"] = sum(1 for x in R if x["S正しい"][0])
        res["H1正しい"] = g("H1正しい")
        res["AとS1が同じ"] = g("AとS1が同じ")
        res["同じのうち正しい"] = sum(1 for x in R if x["AとS1が同じ"] and x["A正しい"])
        res["同じ誤り"] = g("同じ誤り")
        res["要確認のうちAかBが正しい"] = sum(1 for x in R if not x["H"] and (x["A正しい"] or x["S正しい"][0]))
        res["要確認のうちAもBも誤り"] = sum(1 for x in R if not x["H"] and not (x["A正しい"] or x["S正しい"][0]))
        res["S1S2S3が全部同じ"] = g("S全部同じ")
        res["Hの判定がS2かS3で変わる"] = sum(1 for x in R if x["H・S2"] != x["H"] or x["H・S3"] != x["H"])
        res["H1とS1が同じ"] = g("H1とS1が同じ")
        res["Aの決め方が目次"] = sum(1 for x in R if x["A"][3] == "目次")
        res["Aの見出しの答えが正しい"] = sum(1 for x in R if x["A"][3] != "目次" and x["A正しい"])
        return res
    toc = [k for k, v in rows.items() if v["目次"]]
    notoc = [k for k, v in rows.items() if not v["目次"]]
    res = dict(全部=agg(list(rows)), 目次の在る=agg(toc), 目次の無い=agg(notoc), 文書ごと=rows)
    Path(out).write_text(json.dumps(res, ensure_ascii=False, indent=1))
    print(json.dumps({k: res[k] for k in ["全部", "目次の在る", "目次の無い"]}, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    cmd = sys.argv[1]
    {"estimate": lambda: estimate(*sys.argv[2:]), "b": lambda: run_b(*sys.argv[2:6]),
     "judge": lambda: judge(*sys.argv[2:10])}[cmd]()
