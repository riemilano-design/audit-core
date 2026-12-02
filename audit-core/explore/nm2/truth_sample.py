"""便 NM2: 正解の確かめに使う行を選ぶ(見出しは全部・ほかは 15 行、種 20261215)。python3 -I truth_sample.py <組の dir> <文書の名>"""
import json,sys,random
from pathlib import Path
d=Path(sys.argv[1]); n=sys.argv[2]
T=json.loads((d/'truth'/f'{n}.json').read_text())['lines']; I={x['id']:x for x in json.loads((d/'inv'/f'{n}.json').read_text())['lines']}
assert sorted(x['id'] for x in T)==sorted(I), 'ids differ'
heads=[x['id'] for x in T if x['kind']=='見出し']
rest=[x['id'] for x in T if x['kind']!='見出し']
samp=sorted(random.Random(20261215).sample(rest,min(15,len(rest))))
Tm={x['id']:x for x in T}
for i in heads+samp:
    x=Tm[i]; l=I[i]
    print(('H' if i in heads else 'S'),i,x['kind'],x.get('level'),x.get('parent'),'p',l['page'],'y',round(l['y0']),l['text'][:45],'|',x.get('note','')[:40])
