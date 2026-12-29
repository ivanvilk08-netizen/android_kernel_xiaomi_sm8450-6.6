"""One-shot ADB observations. No su, writes to device, wake locks or polling."""
import argparse
import json
import re
import subprocess
from pathlib import Path

SCRIPT = r"""
[ "$(getprop ro.product.device)" = marble ] || [ "$(getprop ro.product.vendor.device)" = marble ] || exit 3
echo kernel "$(uname -r)"
if [ -r /proc/sys/kernel/random/boot_id ]; then
    echo boot "$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)"
fi
echo uptime "$(cut -d' ' -f1 /proc/uptime)"
echo ram_kb "$(awk '/^MemTotal:/{print $2}' /proc/meminfo)"
awk '/^(pgmajfault|pswpin|pswpout|workingset_refault_file|pgscan_direct|compact_stall|allocstall_normal) / {print "count.vm."$1,$2}' /proc/vmstat
for kind in memory cpu io; do
    awk -v kind="$kind" '{sub("total=","",$NF);print "count.psi_us."kind"."$1,$NF}' /proc/pressure/$kind
done
readnum() {
    v=$(cat "$2" 2>/dev/null) || return 0
    echo "$1 $v"
}
for p in /sys/devices/system/cpu/cpufreq/policy*; do
    for attr in scaling_cur_freq scaling_min_freq scaling_max_freq; do
        readnum "${p##*/}.$attr" "$p/$attr"
    done
    awk -v pol="${p##*/}" 'NF==2{print "count.tis."pol"."$1,$2}' "$p/stats/time_in_state"
done
for c in /sys/devices/system/cpu/cpu[0-9]; do
    for p in "$c"/cpuidle/state*; do
        readnum "count.idle_us.${c##*/}.${p##*/}" "$p/time"
    done
done
for a in temp capacity charge_counter current_now voltage_now; do
    readnum "battery.$a" "/sys/class/power_supply/battery/$a"
done
for a in gpuclk min_gpuclk max_gpuclk; do
    readnum "gpu.$a" "/sys/class/kgsl/kgsl-3d0/$a"
done
awk 'NF>=3{print "zram.original_bytes",$1; print "zram.compressed_bytes",$2; print "zram.used_bytes",$3}' /sys/block/zram0/mm_stat
awk '$3=="sda"{print "count.ufs.reads",$4;print "count.ufs.writes",$8;print "count.ufs.io_ms",$13}' /proc/diskstats
for p in /sys/bus/platform/devices/*; do
    case "${p##*/}" in
      *kgsl*|*vidc*|*camera*|*cam-*|*wlan*|*cnss*|*ufs*|*audio*|*usb*|*mdss*|*goodix*|*adsp*|*lpass*|*venus*|*ipa*)
        for attr in runtime_active_time runtime_suspended_time; do
            readnum "count.${p##*/}.$attr" "$p/power/$attr"
        done ;;
    esac
done
echo end 1
"""

def parse(raw):
    data={}
    for line in raw.splitlines():
        pair=line.split()
        if len(pair)!=2: continue
        key,value=pair
        if key=='boot':
            import hashlib
            data[key]=hashlib.sha256(value.encode()).hexdigest()[:16]
        elif key=='kernel':
            data[key]=value
        elif re.fullmatch(r'[a-zA-Z0-9.:_-]+',key) and re.fullmatch(r'-?\d+(?:\.\d+)?',value):
            data[key]=float(value) if '.' in value else int(value)
    if not {'kernel','uptime','ram_kb','end'}<=data.keys() or data.pop('end')!=1:
        raise ValueError('incomplete snapshot')
    return data

def compare(a,b):
    if a.get('boot')!=b.get('boot') or any(a[k]!=b[k] for k in ('kernel','ram_kb')) or b['uptime']<=a['uptime']:
        raise ValueError('use two snapshots from the same boot, in time order')
    result={'boot_checked':'boot' in a,'seconds':b['uptime']-a['uptime'],'deltas':{},'snapshots':{},'reset':[],
            'missing_in_one':sorted(a.keys()^b.keys())}
    for k in sorted(a.keys()&b.keys()):
        if k.startswith('count.'):
            if b[k]<a[k]: result['reset'].append(k)
            else: result['deltas'][k]=b[k]-a[k]
        else:
            result['snapshots'][k]=[a[k],b[k]]
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('paths',nargs='*',type=Path)
    args=p.parse_args()
    if not args.paths:
        run=subprocess.run(['adb','shell','sh','-s'],input=SCRIPT,text=True,
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=45,check=True)
        report=parse(run.stdout)
    elif len(args.paths)==2:
        report=compare(*(json.loads(path.read_text()) for path in args.paths))
    else: p.error('supply zero or two files')
    print(json.dumps(report,indent=2,sort_keys=True))
