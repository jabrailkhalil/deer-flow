from collections import Counter
import json
from pathlib import Path
import sys
import hashlib

def load(root):
    paths=sorted(Path(root).glob('result-original*/original*-results.json'))
    assert len(paths)==24,len(paths)
    rows=[row for p in paths for row in json.loads(p.read_bytes())['rows']]
    assert len(rows)==len({r['blob']for r in rows})==2943
    assert not any(r['issues'] for r in rows)
    return rows

def assess(rows):
    def stats(rr):
        refs=[p for r in rr for p in r["refs"] if p['m']!=p['r']]
        links=[p for r in rr for p in r["checked"] if p['m']!=p['r']]
        old=[(m,r) for row in rr for m,r in row['old'] if m!=r]
        return dict(n=len(rr),unsupported=sum(r['reason']=='format'for r in rr),limit=sum(r['reason']=='limit'for r in rr),
            files=sum(any(p['m']!=p['r'] for p in r["checked"]) for r in rr),
            before=len(old),after=len(links),yes=sum(k['label']=='yes' for k in links),
            no=sum(k['label']=='no' for k in links),unknown=sum(k['label']=='unclear' for k in links),
            refYes=sum(k['label']=='yes' for k in refs),refNo=sum(k['label']=='no'for k in refs),
            compatibleNo=sum(k.get('compatible') is True for k in refs),
            checked=sum(len(r['checked'])for r in rr),
            conflicts=sum(p['conflict'] for p in links),
            far=sum(abs(p['m']-p['r'])>=7 for p in links),ordered=sum(1 for r in rr for p in r["manual"] if p[2]!='review'),
            added=sum(p['added'] for p in links),
            lost=sum(1 for row in rr for m,r in row['old'] if m!=r and not any(p['m']==m and p['r']==r for p in row['checked'])))
    old=[r for r in rows if not r['group'].startswith('set')]
    fresh=[r for r in rows if r['group'].startswith('set') and int(r['group'][3:])<=20]
    held=[r for r in rows if r['group'].startswith('set') and int(r['group'][3:])>20]
    focus=[r for r in old if r['group'] in 'metrics warn logs heat scores final mixed forest defer delayed parallel printed captions svm'.split()]
    assert [len(g) for g in [old,fresh,held,focus]]==[1500,1201,242,840]
    return {k:stats(j)for k,j in (('all',rows),('old',old),('focus',focus),('fresh',fresh),('held',held))}

def records(rows,samples):
    idx={r["blob"]:r for r in rows}
    pairs={}
    for s in samples["notes"]+samples["lessons"]:
        r=idx[s['blob']]
        assert r["repo"]==s["repo"] and r["sha256"]==s["sha256"]
        pair=(s['m'],s['r'])
        link=next((x for x in r['checked'] if (x['m'],x['r'])==pair),None)
        why=next((why for m,n,why in r['manual'] if (m,n)==pair),None)
        prev=list(pair)in r['old']
        if s['verdict']=='no':assert not link
        pairs[s['id']]={'state':"linked" if link else why or "held",'prev':prev}
    return pairs

def render(rows,folder):
    samples=json.loads((folder/'selection.json').read_bytes())
    summary=assess(rows)
    states=records(rows,samples)
    for k,j in (('notes',samples['notes']),('lessons',samples['lessons'])):
        summary[k]=dict(Counter(states[r['id']]['state'] for r in j))
    print(json.dumps(summary,indent=2))
    summary.update(states=states,uiBuild="706b0d8788611183008bc9375364f8ea4da3a83d",checkBuild="e7b3e2e51a2c2d801d54e4db524e1304e323a237",runs={"samples":51972263950,"ci":51975200979,"files":51973562714})
    (folder/'study11.json').write_text(json.dumps(summary,indent=1)+'\n')
    return summary

if __name__=="__main__":
    render(load(sys.argv[1]),Path("lab11"))
