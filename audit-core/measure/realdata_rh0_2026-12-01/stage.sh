# 便 RH0: 保存の席が終わった社を、貯める段まで進め、「原本のまま」の file の並びを出す(RD2 の stage.sh と同じ手順)。
# 使い方: sh stage.sh <RH0 の根> <番号>
R=$1; n=$2; H=$(cd "$(dirname "$0")" && pwd); E=$H/explore_copy
sh $H/place.sh $R $n && python3 -I $E/sv5/build_sv5.py $E $R/base $n >/dev/null && python3 -I $H/orig.py $R/r0/out$n/札.json
