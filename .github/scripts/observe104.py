"""Marble 104 read-only ADB snapshots. No su, polling, settings or writes on device."""
import argparse,json,subprocess
from pathlib import Path
from observe103 import SCRIPT, EXTRA, MORE, parse, report as previous

PROBES=r"""
for d in /sys/class/net/wlan* /sys/class/net/rmnet_data* /sys/class/net/bnep*; do
    for attr in rx_bytes tx_bytes rx_dropped tx_dropped rx_errors tx_errors; do
        readnum "count.net.${d##*/}.$attr" "$d/statistics/$attr"
    done
done
for d in /sys/class/backlight/*; do
    for attr in actual_brightness brightness max_brightness; do
        readnum "backlight.${d##*/}.$attr" "$d/$attr"
    done
done
for d in /sys/class/wakeup/wakeup*; do
    name=$(cat "$d/name" 2>/dev/null) || continue
    case "$name" in
      *wlan*|*cnss*|*bluetooth*|*bt_*|*usb*|*charger*|*audio*|*cam_*|*sensor*|*goodix*|*vidc*|*kgsl*|*timerfd*|*alarm*)
        for attr in wakeup_count event_count total_time_ms; do
            readnum "count.wake.${d##*/}.$name.$attr" "$d/$attr"
        done ;;
    esac
done
for attr in cycle_count charge_full charge_full_design; do
    readnum "battery.$attr" "/sys/class/power_supply/battery/$attr"
done
awk '/^(pgscan_direct|pgsteal_kswapd|workingset_refault_file|pgmajfault|compact_success|allocstall_movable) /{print "count.vm."$1,$2}' /proc/vmstat
awk '$3=="sda"{print "count.ufs.read_ms",$7;print "count.ufs.write_ms",$11}' /proc/diskstats
"""
def capture():
    script=SCRIPT.replace('echo end 1', EXTRA+MORE+PROBES+'\necho end 1')
    r=subprocess.run(['adb','shell','sh','-s'],input=script.encode(),capture_output=True,check=True,timeout=60)
    raw=r.stdout.decode(errors='replace')
    data=parse(raw)
    for line in raw.splitlines():
        key,_,v=line.partition(' ')
        if key in ('last.last_failed_dev','last.last_failed_step','last.last_failed_errno') and v.strip():
            data[key]=v.strip()[:128]
    return data

def report(a,b):
    if not a.get('boot') or not b.get('boot'):
        raise ValueError('Boot ID unavailable. Keep snapshots separate.')
    r=previous(a,b)
    d=r['deltas']
    r['visible_ram_gib']=round(a['ram_kb']/1048576,2)
    r['ufs_mean_ms']={}
    for op in ('read','write'):
        n=d.get('count.ufs.'+op+'s')
        ms=d.get('count.ufs.'+op+'_ms')
        if n and ms is not None:
            r['ufs_mean_ms'][op]=round(ms/n,3)
    r['network_bytes_per_s']={k[10:]:round(v/r['seconds'],2) for k,v in d.items()
                                if k.startswith('count.net.') and k.endswith('_bytes')}
    r['wake_events']=sorted(((k,v) for k,v in d.items() if k.startswith('count.wake.') and
                             k.endswith('.event_count') and v),key=lambda x:-x[1])
    r['unavailable']=[name for name,key in [('network','count.net.'),('wakeup','count.wake.'),
        ('ufs','count.ufs.'),('runtime_pm','count.pci.'),('suspend','count.suspend.'),
        ('psi','count.psi_us.'),('backlight','backlight.'),('battery','battery.temp')]
        if not any(k.startswith(key) for k in (r['snapshots'] if not key.startswith('count.') else d))]
    return r

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',nargs='*',type=Path)
    args=p.parse_args()
    if len(args.paths) not in (0,2): p.error('supply zero or two files')
    print(json.dumps(report(*(json.loads(x.read_text(encoding="utf-8-sig")) for x in args.paths))
                     if args.paths else capture(),indent=2))
