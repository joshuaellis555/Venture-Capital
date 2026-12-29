import json, sys
from collections import defaultdict
from auction_engine.anneal import starter_names
ST=set(starter_names())
rows=[json.loads(l) for l in open('/tmp/sw5/games.jsonl')]
def run(addf):
    hw=0
    for r in rows:
        sc=r['scores']; add=defaultdict(float)
        fp={(p,c):f for p,c,a,f,e in r['card_pts'] if f}
        for f in r['franchised']:
            if f[1] in ST: continue
            add[f[0]]+=addf(f[1], fp.get((f[0],f[1]),0))
        tot=[float(x['total'])+add[i] for i,x in enumerate(sc)]
        fr=[float(x['franchise'])+float(x.get('starter',0))+add[i] for i,x in enumerate(sc)]
        m=max(tot); w=[i for i,t in enumerate(tot) if t==m]
        hw+=sum(((tot[i]-fr[i])/tot[i]>=0.4)/len(w) for i in w)
    return hw/len(rows)
for k in (0,1,2,3): print('flat +%d'%k, round(run(lambda c,f:k),3))
for m in (1.1,1.2,1.3,1.4): print('x%.1f'%m, round(run(lambda c,f:(m-1)*f),3))
