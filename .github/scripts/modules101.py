"""Audit early and late module closure independently, without loading kernel code."""
import hashlib,io,json,sys,zipfile
from graphlib import TopologicalSorter
from pathlib import PurePosixPath

def key(path):
    return PurePosixPath(path).name.removesuffix('.ko').replace('-','_')

def graph(text,names):
    rows={}
    for line in text.splitlines():
        left,right=line.split(':',1)
        name=key(left)
        deps=[key(x) for x in right.split()]
        if name in rows or name not in names or not set(deps)<=names:
            raise ValueError((name,set(deps)-names))
        rows[name]=set(deps)
    if set(rows)!=names: raise ValueError(sorted(names-set(rows)))
    list(TopologicalSorter(rows).static_order())
    return rows

def audit(path):
    summaries=[]
    with zipfile.ZipFile(path) as z:
        for v in ('rootless','nova'):
            layout=json.loads(z.read('payload/'+v+'/module-layout.json'))
            with zipfile.ZipFile(io.BytesIO(z.read('payload/'+v+'/components.zip'))) as c:
                recipe=json.loads(c.read('recipe.json'))
                groups={}
                for part,count in [('vendor_boot',86),('vendor_dlkm',441)]:
                    actions=recipe['vendor_boot']['paths'] if part=='vendor_boot' else recipe['filesystem'][part]
                    def read(p):
                        name=actions[p]['payload']
                        raw=c.read(name)
                        assert name=='files/'+hashlib.sha256(raw).hexdigest()
                        return raw
                    refs={key(p):actions[p]['payload'] for p in layout[part] if p.endswith('.ko')}
                    assert len(refs)==count
                    rows=graph(read('lib/modules/modules.dep').decode(),set(refs))
                    order=[key(x.strip()) for x in read('lib/modules/modules.load').decode().splitlines() if x.strip() and not x.startswith('#')]
                    assert len(set(order))==len(order) and set(order)<=refs.keys()
                    for p in layout[part]:
                        if p.endswith('.ko'):
                            raw=read(p)
                            assert raw.startswith(b'\x7fELF') and raw.endswith(b'~Module signature appended~\n')
                    groups[part]=(refs,rows,order)
                    print(v,part,len(refs),'objects',len(order),'load entries',sum(map(len,rows.values())),'dependency edges')
                early,late=[groups[p][0] for p in ('vendor_boot','vendor_dlkm')]
                assert early.items()<=late.items()
                summaries.append({k:(rows,order) for k,(refs,rows,order) in groups.items()})
    assert summaries[0]==summaries[1]
    return summaries[0]

if __name__=='__main__':
    for bad in ['a: b\nb: a','a: a\nb:', 'a: c\nb:', 'a:\na:', 'a:']:
        try: graph(bad,{'a','b'})
        except ValueError: continue
        raise AssertionError(bad)
    result=audit(sys.argv[1])
    if len(sys.argv)>2:
        assert result==audit(sys.argv[2])
