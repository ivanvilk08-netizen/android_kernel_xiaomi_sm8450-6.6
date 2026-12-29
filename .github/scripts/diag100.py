"""Static inventory for manual review. No automatic timer edits or device writes."""
import json
from pathlib import Path
import re
import subprocess

out = Path('diagnostics')
def inventory():
    rows = []
    calls = re.compile(r'\b(msecs_to_jiffies|ms_to_ktime|msleep|usleep_range|usecs_to_jiffies|ktime_set|ns_to_ktime)\s*\(\s*(?:0\s*,\s*)?([1-9][0-9]*)\b')
    for root in ('src/drivers','modules/qcom/opensource','src/kernel/sched','src/mm'):
        for p in sorted(Path(root).rglob('*.c')):
            if p.is_symlink(): continue
            data = p.read_text(errors='replace')
            for m in calls.finditer(data):
                unit = {'usleep_range':1000,'usecs_to_jiffies':1000,'ktime_set':1000000,'ns_to_ktime':1000000}.get(m[1],1)
                ms = int(m[2])/unit
                if not 1<=ms<=10: continue
                context = data[max(0,m.start()-160):m.start()]
                queued = bool(re.search(r'(delayed_work|mod_timer|hrtimer_start|queue_work|schedule_timeout)',context))
                rows.append(dict(file=str(p),line=data.count('\n',0,m.start())+1,ms=ms,api=m[1],queue_nearby=queued))
    (out/'short-waits.json').write_text(json.dumps(rows,indent=2))
    print(len(rows),'short waits;',sum(r['ms']==5 and r['queue_nearby'] for r in rows),'5ms queue candidates')
    for r in rows:
        if r['ms']==5 and r['queue_nearby'] and ('modules/' in r['file'] or 'ufs' in r['file']): print(r)

def configs():
    seed=Path('out/.config').read_bytes()
    options={'KASAN':'KASAN_GENERIC','KCSAN':'KCSAN_STRICT','UBSAN':'UBSAN_BOUNDS',
             'KFENCE':'','PROVE_LOCKING':'LOCKDEP','KUNIT':'KUNIT_TEST'}
    report={}
    for key,extra in options.items():
        d=Path('diag-'+key).resolve()
        d.mkdir()
        cfg=d/'.config'
        cfg.write_bytes(seed)
        args=['bash','src/scripts/config','--file',str(cfg)]
        for other in options:
            if other!=key: args.extend(['-d',other])
        for option in ['DEBUG_KERNEL',key,*extra.split()]:
            args.extend(['-e',option])
        subprocess.run(args,check=True)
        make=['make','-s','-C','src','O='+str(d),'ARCH=arm64','LLVM=1','LLVM_IAS=1']
        subprocess.run(make+['olddefconfig'],check=True)
        text=cfg.read_text()
        (out/(key+'.config')).write_text(text)
        report[key]={k:'CONFIG_'+k+'=y' in text.splitlines() for k in [key,*extra.split()]}
        print(key,report[key],flush=True)
    (out/'effective.json').write_text(json.dumps(report,indent=2))
    assert seed==Path('out/.config').read_bytes()
    if not all(report[k][k] for k in report):
        raise SystemExit('Some diagnostic profiles unavailable, see effective.json')
if __name__=='__main__':
    inventory()
    configs()
