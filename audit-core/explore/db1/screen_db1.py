"""便 DB1: 測る組の席の画面を作る(便 DB0 の screen と同じ形。業種の名だけを替える)。規則の file ではない。

使い方: python3 -I screen_db1.py <素材の folder> <画面の folder> <業種,業種,...>
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "db0"))
import db0  # noqa: E402

folder, outdir, inds = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3].split(",")
db0.INDS = inds
db0.screen(folder, outdir)
