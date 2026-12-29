"""Read-only, two-snapshot comparison on the same Marble boot. No root required."""
import argparse, json, subprocess
from pathlib import Path
from observe100 import SCRIPT, parse, compare

EXTRA = r"""
for f in /sys/power/suspend_stats/{success,fail,failed_freeze,failed_suspend}; do
    readnum "count.suspend.${f##*/}" "$f"
done
for d in /sys/class/thermal/thermal_zone*; do
    kind=$(cat "$d/type" 2>/dev/null) || continue
    case "$kind" in
      *cpu*|*gpu*|*skin*|*battery*|*soc*|*usb*) readnum "temp.${d##*/}.$kind" "$d/temp";;
    esac
done
for d in /sys/class/power_supply/{usb,wireless}; do
    readnum "online.${d##*/}" "$d/online"
done
for d in /sys/class/usb_role/*; do
    role=$(cat "$d/role" 2>/dev/null) || continue
    case "$role" in host) echo usb.host 1;; device|none) echo usb.host 0;; esac
done
awk '/^(MemAvailable|SwapFree|SwapTotal):/{print "mem_kb."$1,$2}' /proc/meminfo
awk '/^(pgsteal_direct|pgscan_kswapd|compact_fail|oom_kill|workingset_refault_anon) / {print "count.vm."$1,$2}' /proc/vmstat
"""
def capture():
    script=SCRIPT.replace('echo end 1',EXTRA+'\necho end 1')
    r=subprocess.run(['adb','shell','sh','-s'],input=script.encode(),capture_output=True,check=True,timeout=60)
    return parse(r.stdout.decode(errors='replace'))

def report(a,b):
    result=compare(a,b)
    d=result['deltas']
    result['pressure_percent']={k[13:]:round(v/(10000*result['seconds']),3)
        for k,v in d.items() if k.startswith('count.psi_us.')}
    active={}
    suffix='.runtime_active_time'
    for k,v in d.items():
        if not k.endswith(suffix): continue
        dev=k[:-len(suffix)]
        idle=d.get(dev+'.runtime_suspended_time')
        if idle is not None and v+idle>0:
            active[dev[6:]]=round(100*v/(v+idle),2)
    result['runtime_pm_active_percent']=active
    result['battery_temp_change_C']=None
    if 'battery.temp' in a and 'battery.temp' in b:
        result['battery_temp_change_C']=round((b['battery.temp']-a['battery.temp'])/10,1)
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',nargs='*',type=Path)
    args=p.parse_args()
    if len(args.paths) not in (0,2): p.error('supply zero or two files')
    print(json.dumps(report(*(json.loads(x.read_text(encoding="utf-8-sig")) for x in args.paths))
                     if args.paths else capture(),indent=2))
