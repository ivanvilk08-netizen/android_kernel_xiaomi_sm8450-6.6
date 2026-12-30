"""Marble 103. Read-only ADB diagnostics for a single boot. No root."""
import argparse,json,subprocess
from pathlib import Path
from observe102 import SCRIPT, EXTRA, parse, report as base_report

MORE=r"""
for d in /sys/bus/pci/devices/*; do
    for attr in runtime_active_time runtime_suspended_time; do
        readnum "count.pci.${d##*/}.$attr" "$d/power/$attr"
    done
done
for d in /sys/class/power_supply/usb /sys/class/power_supply/wireless; do
    readnum "online.${d##*/}" "$d/online"
done
for key in success fail failed_freeze failed_prepare failed_suspend failed_suspend_late failed_suspend_noirq failed_resume failed_resume_early failed_resume_noirq; do
    readnum "count.suspend.$key" "/sys/power/suspend_stats/$key"
done
for key in last_failed_dev last_failed_step last_failed_errno; do
    value=$(cat "/sys/power/suspend_stats/$key" 2>/dev/null) || continue
    echo "last.$key $value"
done
"""
def capture():
    script=SCRIPT.replace('echo end 1', EXTRA+MORE+'\necho end 1')
    r=subprocess.run(['adb','shell','sh','-s'],input=script.encode(),capture_output=True,check=True,timeout=60)
    raw=r.stdout.decode(errors='replace')
    data=parse(raw)
    for line in raw.splitlines():
        key,_,v=line.partition(' ')
        if key in ('last.last_failed_dev','last.last_failed_step','last.last_failed_errno') and v.strip():
            data[key]=v.strip()[:128]
    return data

def report(a,b):
    r=base_report(a,b)
    d=r['deltas']
    r['suspend']={'success':d.get('count.suspend.success'),'fail':d.get('count.suspend.fail')}
    if d.get('count.suspend.fail',0)>0:
        r['suspend']['last_failure_snapshot']={k[5:]:v for k,v in b.items() if k.startswith('last.')}
    r['cpu_frequency_share_percent']={}
    for policy in ('policy0','policy4','policy7'):
        prefix='count.tis.'+policy+'.'
        times={k[len(prefix):]:v for k,v in d.items() if k.startswith(prefix)}
        total=sum(times.values())
        if total and not any(k.startswith(prefix) for k in r['reset']+r['missing_in_one']):
            r['cpu_frequency_share_percent'][policy]={f:round(100*t/total,3) for f,t in times.items()}
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',nargs='*',type=Path)
    args=p.parse_args()
    if len(args.paths) not in (0,2): p.error('supply zero or two files')
    print(json.dumps(report(*(json.loads(x.read_text(encoding="utf-8-sig")) for x in args.paths))
                     if args.paths else capture(),indent=2))
