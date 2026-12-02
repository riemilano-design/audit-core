"""便 NM2: 正解を作る席に見せる頁の画(PNG)を作る。目録に出る頁だけ。python3 -I render_pages.py <PDF> <目録の json> <出す folder>"""
import sys, json
from pathlib import Path
sys.path.append(str(Path.home()/"Library/Python/3.9/lib/python/site-packages"))
import fitz
pdf, inv, out = sys.argv[1:4]
pages = sorted({l["page"] for l in json.loads(Path(inv).read_text())["lines"]})
Path(out).mkdir(parents=True, exist_ok=True)
d = fitz.open(pdf)
for p in pages:
    d[p].get_pixmap(matrix=fitz.Matrix(1.6, 1.6)).save(f"{out}/page{p}.png")
print(pages)
