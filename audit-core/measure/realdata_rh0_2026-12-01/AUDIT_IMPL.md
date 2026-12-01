# 監査 ― 便 RH0 の実装(2026-12-01・commit の前)

席: step-auditor(独立。読むだけ。cache と scratchpad の素材は読ませていない)。判定: **GO**。凍結: 監査の始めと終わりで、この folder の 35 file の sha256 は全部一致した。

## 確かめた事(席の報告の要旨)

1. `explore_copy/` と `briefs/` の 28 file は、写し・元・`SOURCES.json` の sha256 が全部一致(`BRIEF_FILL_STORE.md` の元は `explore/sv1/BRIEF_FILL.md`)。
2. `select.py` は封 §1 (a)〜(e)・追記 1・追記 2 の (f) のとおり。(f) の正規表現は合成した名で、jpcrp を通し jpsps を落とすことを確かめた。
3. `build.py` は `build_rd0.py` の 1 社分の手順から決算短信を外した物。RD2 の代わりの要素の規則との違い 2 つは結果を変えない(先に代わりの値を入れてから「無い」を作る・`value` に contexts を渡す)。
4. `tally.py` は `tally_rd2.py` と同じ形で、予測の判定は封 §6 の境と同じ。読む key は全部 `tally_rd0` の出力に在る。
5. 記録に会社の名・コード・docID・file の名・値の欄は無い(数・sha256 の頭 12 字だけ)。
6. engine(`core/`・`adapters/`)の変更 0。

## 注記(直さなくてよい。結果の文書に書く)

- (e) の数えには「提出者が読めない」が混ざる(この選びでは (e) は 0)。
- `place.sh`・`orig.py`・`stage.sh` は記録から回復した手順で、RD2 の時と byte で同じかは確かめていない。
- 門と記録は結果の後に作る(封 §4)。試験 file を足す時に SUITE_COVERAGE を直す。
