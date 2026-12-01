S=$1; n=$2
mkdir -p $S/r0/out$n $S/r2/out$n $S/r3/out$n $S/r4/out$n $S/base $S/out$n $S/r1/out$n $S/ask/out$n
[ -e $S/r0/co$n ] || ln -s $S/co$n $S/r0/co$n
[ -e $S/base/r0 ] || ln -s $S/r0 $S/base/r0
cp $S/save$n/札.json $S/r0/out$n/; echo '{"行": []}' > $S/r0/out$n/答え.json
cp $S/save$n/紛れ.json $S/r2/out$n/; cp $S/save$n/標準.json $S/r3/out$n/; cp $S/save$n/種類.json $S/r4/out$n/