# 試験の仕掛け: ページの写しから通信を止める 1 行を外し、手元の file を順に読ませて結果を <pre id="out"> に書く数行を足す。
import sys, re
src, dst, mode = sys.argv[1], sys.argv[2], sys.argv[3]
s = open(src, encoding="utf-8").read()
s2 = re.sub(r'<meta http-equiv="Content-Security-Policy"[^>]*>\n', "", s, count=1)
assert s2 != s
H = r'''
<pre id="out"></pre>
<script>
(async () => {
  const get = u => new Promise((ok, ng) => { const x = new XMLHttpRequest(); x.open("GET", u); x.responseType = "arraybuffer"; x.onload = () => ok(x.response); x.onerror = () => ng(new Error("xhr " + u)); x.send(); });
  const [root, list] = decodeURIComponent(location.hash.slice(1)).split("|"), res = [];
  for (const d of list.split(",")) {
    try {
      const p = await enCheck.prepare(await get(root + "/" + d + "/jp.zip"), await get(root + "/" + d + "/en.pdf"));
      const r = enCheck.compare(p.jp, p.en);
      const o = { d, en_n: r.en_n, cands: r.cands.length, full: r.full, unit: r.unit.groups.map(g => g.verdict), period: r.period ? r.period.groups.map(g => ({ v: g.verdict, f: g.f, page: g.page, n: g.n, ok: g.ok, bad: Object.fromEntries(g.bad), order: g.order })) : null, judged: r.period ? r.period.judged : null };
      if (MODE === "w1") {   // 公開版・単位の版と同じかを見るための出力(期の欄を除く)
        o.w1 = JSON.stringify({ cands: r.cands.map(c => [c.kind, c.part, c.jp.f, c.jp.name, c.jp.c, c.jp.v, c.jp.s, c.en.v, c.en.s, c.en.page, c.en.pos]), groups: r.groups.map(g => [g.key, g.n]), byFile: r.byFile.map(b => [b.f, b.facts, b.eq]), full: r.full, unit: r.unit.groups.map(g => [g.f, g.page, g.k, g.scale, g.n, g.verdict]), seen: r.unit.seen, judged: r.unit.judged });
      }
      if (MODE === "inject") {
        // 注入(封 §4): 英文の日付 1 個の年を 1 つ戻す(A)・隣り合う 2 個の日付(年月日が違う)を入れ替える(B)。PDF の字そのものは変えず、読んだ後の日付を変えて期の判定だけを当て直す
        const base = r.period, flag = pc => pc.groups.some(g => g.verdict === "diff_miss" || g.verdict === "diff_order");
        const ends = new Map(); for (const q of r.pairs) if (q.jp.end) { const s = ends.get(q.en.page) || new Set(); s.add(q.jp.end); ends.set(q.en.page, s); }
        const cnt = {}, add = k => { cnt[k] = (cnt[k] || 0) + 1; };
        const yr = y => String(+y.slice(0, 4) - 1) + y.slice(4);
        o.baseFlag = flag(base);
        if (!o.baseFlag) for (const pg of [...ends.keys()].sort((a, b) => a - b)) {
          const ds = p.en.dates[pg - 1], lab = i => Math.min(base.used.get(pg + "|" + ds[i].pos) || 0, 3), endt = i => ends.get(pg).has(ds[i].ymd) ? "end" : "other";
          for (let i = 0; i < ds.length; i++) {
            const d2 = p.en.dates.slice(); d2[pg - 1] = ds.map((d, k) => k === i ? { ...d, ymd: yr(d.ymd) } : d);
            add("A|" + lab(i) + "|" + endt(i) + "|" + flag(enCheck.periodCheck(r.pairs, d2)));
          }
          for (let i = 0; i + 1 < ds.length; i++) {
            if (ds[i].ymd === ds[i + 1].ymd) continue;
            const d2 = p.en.dates.slice(); d2[pg - 1] = ds.map((d, k) => k === i ? { ...d, ymd: ds[i + 1].ymd } : k === i + 1 ? { ...d, ymd: ds[i].ymd } : d);
            add("B|" + Math.min(lab(i), lab(i + 1)) + "|" + flag(enCheck.periodCheck(r.pairs, d2)));
          }
        }
        o.inj = cnt;
      }
      if (MODE === "dump") { o.texts = p.en.texts; o.dates = p.en.dates; o.pairs = r.pairs.map(q => ({ part: q.part, f: q.jp.f, c: q.jp.c, end: q.jp.end, name: q.jp.name, v: q.jp.v, page: q.en.page, pos: q.en.pos })); }
      res.push(o);
    } catch (e) { res.push({ d, err: String(e && e.message || e) }); }
  }
  document.getElementById("out").textContent = JSON.stringify(res);
  document.title = "DONE";
})();
</script>
</body>'''.replace("MODE", '"' + mode + '"')
s2 = s2.replace("</body>", H, 1)
open(dst, "w", encoding="utf-8").write(s2)
