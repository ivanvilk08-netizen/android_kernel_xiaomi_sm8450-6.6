#!/system/bin/sh
# Two snapshots only. Run in Termux or Android shell. No writes to system settings.
umask 077
# Profiles are transient. No rooting, remounts or writes to thermal controls.
profiles() {
 set -- /sys/module/*/parameters/marble_profile
 [ "$#" = 2 ] || { echo "Expected both Marble 71 driver parameters. No change."; return 1; }
 a=$1; b=$2
 olda=$(cat "$a") && oldb=$(cat "$b") || return 1
 printf '%s=%s\n%s=%s\n' "$a" "$olda" "$b" "$oldb"
 [ "$profile" = status ] && return 0
 [ "$(id -u)" = 0 ] && [ -w "$a" ] && [ -w "$b" ] || { echo "Needs root and write access to both drivers."; return 1; }
 case "$profile" in
  battery) target=0;; balanced) target=1;; performance) target=2;; gaming) target=3;;
  *) echo "battery | balanced | performance | gaming"; return 1;;
 esac
 case "$olda:$oldb" in [0-3]:[0-3]) ;; *) echo "Unexpected parameter values"; return 1;; esac
 rollback() {
  echo "$olda" > "$a" && echo "$oldb" > "$b" || echo "Rollback incomplete. Reboot for Balanced."
 }
 trap 'rollback; exit 1' HUP INT TERM
 if echo "$target" > "$a" && echo "$target" > "$b" &&
    [ "$(cat "$a")" = "$target" ] && [ "$(cat "$b")" = "$target" ]; then
  trap - HUP INT TERM
  echo "Applied $profile until reboot."
 else
  trap - HUP INT TERM
  rollback
  return 1
 fi
}
case "$1" in
 status|battery|balanced|performance|gaming) profile=$1; profiles; exit $?;;
esac
dir=${HOME:-/data/local/tmp}
[ -w "$dir" ] || dir=/data/local/tmp
base="$dir/.marble71-start"
case "$1" in
 start) [ ! -e "$base" ] || { echo "Use stop first."; exit 1; };;
 stop) [ -f "$base" ] || { echo "Run start first."; exit 1; };;
 *) echo "Use start, stop, status, battery, balanced, performance or gaming"; exit 1;;
esac
tmp=$(mktemp "$dir/.marble.XXXXXX") || exit 1
trap 'rm -f "$tmp"' EXIT
node() {
 value=$(cat "$2" 2>/dev/null) || return 0
 printf '%s %s\n' "$1" "$value"
}
snapshot() {
 echo "kernel $(uname -r)"
 echo "time $(awk '{print $1}' /proc/uptime)"
 node boot /proc/sys/kernel/random/boot_id
 for key in capacity charge_counter temp status; do
  node "$key" "/sys/class/power_supply/battery/$key"
 done
 for i in 0 4 7; do
  cpu=/sys/devices/system/cpu
  p=$cpu/cpufreq/policy$i
  for state in "$cpu/cpu$i"/cpuidle/state*; do
   node "idle.$i.${state##*/}" "$state/time"
  done
  for key in scaling_governor scaling_min_freq scaling_max_freq; do node "$i.$key" "$p/$key"; done
  for key in enable active_cpus need_cpus offline_delay_ms; do node "$i.$key" "$cpu/cpu$i/core_ctl/$key"; done
  for key in up_rate_limit_us down_rate_limit_us hispeed_load; do node "$i.$key" "$p/walt/$key"; done
  awk -v c="$i" 'NF==2{print "ticks."c"."$1,$2}' "$p/stats/time_in_state" 2>/dev/null
 done
 g=/sys/class/kgsl/kgsl-3d0
 node gpu.gov "$g/devfreq/governor"
 node gpu.min "$g/devfreq/min_freq"
 node gpu.max "$g/devfreq/max_freq"
 node sleep_ms /sys/power/suspend_stats/marble_sleep_ms
 node last_error /sys/power/suspend_stats/last_failed_errno
 node mem_sleep /sys/power/mem_sleep
 node gpu.thermal "$g/thermal_pwrlevel"
 for file in /sys/module/*/parameters/marble_profile; do node "$file" "$file"; done
 node mglru /sys/kernel/mm/lru_gen/enabled
 node swappiness /proc/sys/vm/swappiness
 for z in /sys/block/zram*; do
  awk -v z="${z##*/}" '$3>0 {printf "%s.ratio_with_overhead %.2f\n",z,$1/$3}' "$z/mm_stat" 2>/dev/null
  for k in disksize comp_algorithm mm_stat io_stat bd_stat; do node "${z##*/}.$k" "$z/$k"; done
 done
 awk '/^(pswpin|pswpout|pgmajfault|allocstall_normal|workingset_refault_anon|workingset_refault_file) /{print "vm."$1,$2}' /proc/vmstat 2>/dev/null
 awk '/^(some|full) /{split($NF,a,"=");print "psi."$1,a[2]}' /proc/pressure/memory 2>/dev/null
 for disk in /sys/block/sd*; do
  node "${disk##*/}.scheduler" "$disk/queue/scheduler"
  node "${disk##*/}.stats" "$disk/stat"
 done
 for h in /sys/bus/platform/drivers/ufshcd-qcom/*ufs*; do
  for k in auto_hibern8 power/runtime_status power/runtime_suspended_time; do node "ufs.${h##*/}.$k" "$h/$k"; done
 done
 for fs in /sys/fs/f2fs/*; do
  for k in lifetime_write_kbytes dirty_segments free_segments; do node "fs.${fs##*/}.$k" "$fs/$k"; done
 done
 for t in /sys/class/thermal/thermal_zone*; do
  name=$(cat "$t/type" 2>/dev/null) || continue
  case "$name" in cpuss*|gpuss*|battery|skin*) node "temp.$name" "$t/temp";; esac
 done
 node usb.role /sys/class/typec/port0/data_role
 node usb.power /sys/class/typec/port0/power_role
 node charge.online /sys/class/power_supply/usb/online
 if [ "$(id -u)" = 0 ]; then
  dmesg 2>/dev/null | awk 'BEGIN{IGNORECASE=1} {line=tolower($0); if(line !~ /fail|error|timeout|warn|stall|leak|hung task/) next; split("ufs kgsl wlan bluetooth usb charger camera sensor f2fs watchdog",keys," ");for(i in keys) if(index(line,keys[i])) c[keys[i]]++}END{for(k in c) print "log."k,c[k]}'
 fi
 node suspend.ok /sys/power/suspend_stats/success
 node suspend.fail /sys/power/suspend_stats/fail
 for w in /sys/class/wakeup/wakeup*; do
  n=$(cat "$w/name" 2>/dev/null) || continue
  case "$n" in *wlan*|*wifi*|*qca*|*WLAN*|*cnss*|*bluetooth*|*bt_*|*ufs*|*qcom_rx*|*alarm*) node "wake.${w##*/}.$n" "$w/wakeup_count";; esac
 done
 if [ "$(id -u)" = 0 ] || [ "$(id -u)" = 2000 ]; then
  dumpsys battery 2>/dev/null | awk '/^  level:/{print "level",$2} /Charge counter:/{print "counter",$NF} /powered: true/{print "plugged",1}'
  dumpsys power 2>/dev/null | grep -m1 'mWakefulness='
 fi
}
snapshot > "$tmp"
if [ "$1" = start ]; then
 mv "$tmp" "$base" || exit 1
 grep -Eq "^(charge_counter|counter) " "$base" || echo "Charge counter unavailable. Record battery % manually."
 echo "Started. Leave unplugged. Use stop after the test."
 exit 0
fi
report=$(mktemp "$dir/Marble71-XXXXXX") || exit 1
awk 'NR==FNR{a[$1]=$2;next}{b[$1]=$2}
END{
 dt=b["time"]-a["time"]
 if(dt<=0 || a["kernel"]!=b["kernel"] || a["boot"]!=b["boot"]){print "Invalid interval or reboot";exit 1}
 print "seconds",dt
 if("sleep_ms" in a && "sleep_ms" in b){
  ds=(b["sleep_ms"]-a["sleep_ms"])/1000
  if(ds>=0 && ds<=dt+0.1) printf "suspended %.1f s (%.1f%%)\n",ds,100*ds/dt
 }
 if("zram0.mm_stat" in b)print "zram0 uncompressed bytes",b["zram0.mm_stat"]
 if(!("boot" in a && "boot" in b)) print "Boot ID unavailable. Discard if rebooted."
 for(k in b)if(k in a && k~/^(wake|suspend|ticks|vm|psi|idle)\./ && b[k]+0>=a[k]+0 && b[k]!=a[k])print "delta",k,b[k]-a[k]
 key=("counter" in a && "counter" in b)?"counter":"charge_counter"
 if(a[key]+0>0 && b[key]+0>0 && a[key]+0>=b[key]+0 && !a["plugged"] && !b["plugged"] && !a["charge.online"] && !b["charge.online"] && a["status"]!="Charging" && b["status"]!="Charging")
  printf "estimated mAh/h if unplugged throughout: %.2f\n",(a[key]-b[key])*3.6/dt
 else print "No usable discharge counter"
}' "$base" "$tmp" > "$report" || { cat "$report"; exit 1; }
for file in "$base" "$tmp"; do
 echo "--- snapshot ---"
 grep -v '^boot ' "$file"
done >> "$report"
rm -f "$base"
cat "$report"
echo "$report"
