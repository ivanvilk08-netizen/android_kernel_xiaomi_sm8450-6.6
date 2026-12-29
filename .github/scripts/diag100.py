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
        if r['ms']==5 and r['queue_nearby']: print(r)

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
        if key=='KASAN': args.extend(['-d','KASAN_HW_TAGS','-d','KASAN_SW_TAGS'])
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
    if not all(all(v.values()) for v in report.values()):
        raise SystemExit('Some diagnostic profiles unavailable, see effective.json')
if __name__=='__main__':
    inventory()
    configs()

def analyze():
    import shlex
    d=Path('diag-KUNIT').resolve()
    make=['make','-s','-j3','-C','src','O='+str(d),'ARCH=arm64','LLVM=1','LLVM_IAS=1']
    targets=['drivers/ufs/host/ufs-qcom.o','drivers/devfreq/governor_msm_adreno_tz.o',
             'drivers/block/zram/zram_drv.o','kernel/sched/walt/input-boost.o']
    with (out/'sparse.log').open('w') as stream:
        subprocess.run(make+['C=2','CHECK=sparse','lib/kunit/kunit-test.o',*targets],
                       stdout=stream,stderr=subprocess.STDOUT,check=True)
    if "context imbalance in 'ufs_qcom_testbus_config'" in (out/"sparse.log").read_text():
        raise ValueError("UFS test bus lock imbalance")
    rule=Path('src/scripts/coccinelle/misc/cond_no_effect.cocci')
    assert rule.exists()
    for target in targets:
        obj=d/target
        cmd=obj.with_name('.'+obj.name+'.cmd').read_text().splitlines()[0].split(':=',1)[1]
        args=shlex.split(cmd.split(';')[0])
        assert Path(args[0]).name=='clang'
        args=[arg for arg in args[1:] if not arg.startswith(("-Wp,-M","-Werror","-flto","-fsanitize","-fno-sanitize","-fsplit-lto","-fvisibility"))]
        i=args.index('-o')
        del args[i:i+2]
        args.remove('-c')
        with (out/(obj.stem+'.clang.log')).open('w') as stream:
            subprocess.run(['clang','--analyze','-Xanalyzer','-analyzer-output=text','-Wno-error',*args],
                           cwd=d,stdout=stream,stderr=subprocess.STDOUT,check=True,timeout=240)
        with (out/(obj.stem+'.spatch.log')).open('w') as stream:
            subprocess.run(['spatch','--sp-file',str(rule),str(Path('src',target).with_suffix('.c')),
                            '-D','report','--very-quiet'],stdout=stream,stderr=subprocess.STDOUT,
                           check=True,timeout=120)
        print('Analyzed',target)
    for p in out.glob('*.log'):
        print(p.name,p.stat().st_size)
        print('\n'.join(l for l in p.read_text(errors='replace').splitlines() if 'warning:' in l or 'error:' in l)[:1500])

if __name__=='__main__':
    analyze()
