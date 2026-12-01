# index_report.html から、リンクで開く版(artifact)を作る。リンクの版ではダウンロードと印刷が止められるので、
# 「結果を残す」の欄を「候補の一覧をコピー(タブ区切り。Excel に貼れる)」に差し替える。照合のコードは変えない。
import sys, re
src, dst = sys.argv[1], sys.argv[2]
s = open(src, encoding="utf-8").read()
def rep(a, b):
    global s
    assert s.count(a) == 1, a[:70]; s = s.replace(a, b)
# 外枠(公開の時に包まれる)と、通信を止める設定(artifact の側の設定に任せる。公開中の版と同じ)を外す
s = re.sub(r'(?s)^<!doctype html>\n<html lang="ja">\n<head>\n<meta charset="utf-8">\n<meta name="viewport"[^>]*>\n<!--[^\n]*-->\n<meta http-equiv="Content-Security-Policy"[^>]*>\n', "", s, count=1)
assert not s.startswith("<!doctype")
rep("<title>英文決算短信の数字の点検(レポート保存の試作)</title>", '<title>英文決算短信の数字の点検(試作)</title>\n<meta name="claude:viewport-fit-sides" content="cover">')
rep("</style>\n</head>\n<body>\n", "</style>\n")
s = re.sub(r"</body>\n</html>\n?$", "", s); assert "</html>" not in s[-20:]
rep("<h1>英文決算短信の数字の点検(単位と期の字・レポート保存の試作・非公開)</h1>", "<h1>英文決算短信の数字の点検(単位と期の字の試作)</h1>")
rep("<li>結果は、レポート(HTML 1 枚)・候補の一覧(CSV)・印刷(PDF に保存)で残せます。保存した file はこのブラウザの中で作り、どこにも送りません。</li>",
    "<li>結果は、レポート(HTML 1 枚)・候補の一覧(CSV)で保存するか、候補の一覧をコピーして Excel などに貼り付けられます。保存の前に、確かめの画面が出ます。このリンクの版では印刷は使えません。</li>")
rep('''  h += `<div class="panel" id="tools"><h2>結果を残す</h2><div class="row"><button id="sv-html">レポートを保存(HTML)</button><button id="sv-csv" class="ghost">候補の一覧を保存(CSV)</button><button id="sv-print" class="ghost">印刷・PDF で保存</button></div><p class="sub" style="margin-top:8px">レポートには、入れた file の名・照らした日時・上の結果の全部・この道具が見るもの / 見ないものが入ります。</p></div>`;''',
    '''  h += `<div class="panel" id="tools"><h2>結果を残す</h2><div class="row"><button id="sv-html" hidden>レポートを保存(HTML)</button><button id="sv-csv" class="ghost" hidden>候補の一覧を保存(CSV)</button><button id="sv-copy" class="ghost">候補の一覧をコピー</button><span class="sub" id="sv-msg"></span></div><p class="sub" style="margin-top:8px">レポートには、入れた file の名・照らした日時・上の結果の全部・この道具が見るもの / 見ないものが入ります。コピーはタブ区切りの表で、Excel などに貼り付けられます。</p><textarea id="sv-text" readonly hidden style="width:100%;height:8em;margin-top:8px;font:12px var(--mono)"></textarea></div>`;''')
rep('''  $("sv-html").addEventListener("click", () => save(fileBase(last) + ".html", new Blob([reportHtml(last)], { type: "text/html;charset=utf-8" })));
  $("sv-csv").addEventListener("click", () => save(fileBase(last) + "_候補.csv", new Blob(["\\ufeff" + csvText(last)], { type: "text/csv;charset=utf-8" })));
  $("sv-print").addEventListener("click", () => { document.querySelectorAll("#res details").forEach(d => d.open = true); window.print(); });''',
    '''  const say = t => { $("sv-msg").textContent = t; };
  const offer = (name, data) => DL.save({ filename: name, data }).then(() => say("保存しました"), e => say(e && e.code === "declined" ? "保存をやめました" : "この画面では保存できません。コピーをお使いください"));
  if (DL) { $("sv-html").hidden = false; $("sv-csv").hidden = false;
    $("sv-html").addEventListener("click", () => offer(fileBase(last) + ".html", reportHtml(last)));
    $("sv-csv").addEventListener("click", () => offer(fileBase(last) + "_候補.csv", "\ufeff" + csvText(last))); }
  $("sv-copy").addEventListener("click", () => {
    const t = tsvText(last);
    const fall = () => { const a = $("sv-text"); a.value = t; a.hidden = false; a.focus(); a.select(); $("sv-msg").textContent = "下の欄を選んでコピーしてください"; };
    try { navigator.clipboard.writeText(t).then(() => { $("sv-msg").textContent = "コピーしました"; }, fall); } catch (e) { fall(); }
  });''')
rep('''  return rows.map(r => r.map(q).join(",")).join("\\r\\n") + "\\r\\n";''',
    '''  if (L.tsv) return rows.map(r => r.map(v => { let s = String(v == null ? "" : v).replace(/[\\t\\r\\n]+/g, " "); if (/^([=+@]|-(?!\\d))/.test(s)) s = "'" + s; return s; }).join("\\t")).join("\\n") + "\\n";
  return rows.map(r => r.map(q).join(",")).join("\\r\\n") + "\\r\\n";''')
rep("// ---- 結果を残す(レポート・CSV・印刷)----", "// ---- 結果を残す(リンクの版: 保存は viewer の downloads を通す。使えない画面ではコピー)----\nconst tsvText = L => csvText({ ...L, tsv: true });\nlet DL = null; try { window.claude?.use?.(\"downloads\").then(d => { DL = d; }, () => {}); } catch (e) {}")
s = re.sub(r"\nfunction save\(name, blob\) \{[^\n]*\}", "", s, count=1)   # リンクの版では使わない(保存は downloads を通す)
assert "function save(" not in s
open(dst, "w", encoding="utf-8").write(s)
