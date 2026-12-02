"""測った後の比べ(凍らせた nm0.py は変えない): 向きの「減」を増減・増減率の主張にだけ効かせた場合。"""
import sys
sys.path.insert(0, sys.argv[1])
import nm0  # noqa: E402
_orig = nm0.verdict
def verdict(idx, c):
    if c.get("direction") == "減" and str(c.get("kind")) not in ("増減", "増減率"):
        c = dict(c, direction="not_stated")
    return _orig(idx, c)
nm0.verdict = verdict
nm0.judge(*sys.argv[2:7])
