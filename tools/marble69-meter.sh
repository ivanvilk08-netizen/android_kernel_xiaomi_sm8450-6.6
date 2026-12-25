#!/system/bin/sh
# Two snapshots only. Run in Termux or Android shell. No writes to system settings.
umask 077
dir=${HOME:-/data/local/tmp}
[ -w "$dir" ] || dir=/data/local/tmp
base="$dir/.marble69-start"
case "$1" in
 start) [ ! -e "$base" ] || { echo "Use stop first."; exit 1; };;
 stop) [ -f "$base" ] || { echo "Run start first."; exit 1; };;
 *) echo "Use start or stop"; exit 1;;
esac
tmp=$(mktemp "$dir/.marble.XXXXXX") || exit 1
trap 'rm -f "$tmp"' EXIT
node() {
 value=$(cat "$2" 2>/dev/null) || return 0
 printf '%s %s\n' "$1" "$value"
}
snapshot() {
 echo "kernel $(uname -r)"
 echo "time $(awk '{print int($1)}' /proc/uptime)"
 node boot /proc/sys/kernel/random/boot_id
 for key in capacity charge_counter temp status; do
  node "$key" "/sys/class/power_supply/battery/$key"
 done
 for i in 0 4 7; do
  cpu=/sys/devices/system/cpu
  p=$cpu/cpufreq/policy$i
  for key in scaling_governor scaling_min_freq scaling_max_freq; do node "$i.$key" "$p/$key"; done
  for key in enable active_cpus need_cpus offline_delay_ms; do node "$i.$key" "$cpu/cpu$i/core_ctl/$key"; done
  for key in up_rate_limit_us down_rate_limit_us hispeed_load; do node "$i.$key" "$p/walt/$key"; done
  awk -v c="$i" 'NF==2{print "ticks."c"."$1,$2}' "$p/stats/time_in_state" 2>/dev/null
 done
 g=/sys/class/kgsl/kgsl-3d0
 node gpu.gov "$g/devfreq/governor"
 node gpu.min "$g/devfreq/min_freq"
 node gpu.max "$g/devfreq/max_freq"
 node suspend.ok /sys/power/suspend_stats/success
 node suspend.fail /sys/power/suspend_stats/fail
 for w in /sys/class/wakeup/wakeup*; do
  n=$(cat "$w/name" 2>/dev/null) || continue
  case "$n" in *wlan*|*wifi*|*qca*|*WLAN*|*cnss*) node "wake.${w##*/}.$n" "$w/wakeup_count";; esac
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
report="$dir/Marble69-$(date +%Y%m%d-%H%M%S).txt"
awk 'NR==FNR{a[$1]=$2;next}{b[$1]=$2}
END{
 dt=b["time"]-a["time"]
 if(dt<=0 || a["kernel"]!=b["kernel"] || a["boot"]!=b["boot"]){print "Invalid interval or reboot";exit 1}
 print "seconds",dt
 for(k in b)if(k in a && k~/^(wake|suspend|ticks)\./ && b[k]>=a[k] && b[k]!=a[k])print "delta",k,b[k]-a[k]
 key=("counter" in a && "counter" in b)?"counter":"charge_counter"
 if(a[key]+0>0 && b[key]+0>0 && a[key]+0>=b[key]+0 && !a["plugged"] && !b["plugged"] && a["status"]!="Charging" && b["status"]!="Charging")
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
