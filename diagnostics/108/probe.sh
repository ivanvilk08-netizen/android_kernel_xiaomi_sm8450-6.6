[ "$(getprop ro.product.device)" = marble ] || [ "$(getprop ro.product.vendor.device)" = marble ] || exit 3
echo kernel "$(uname -r)"
echo rom "$(getprop ro.build.version.incremental)"
id=$(cat /proc/sys/kernel/random/boot_id 2>/dev/null)
if [ -z "$id" ]; then
  n=$(settings get global boot_count 2>/dev/null)
  case "$n" in ''|*[!0-9]*) exit 4;; *) id="count-$n";; esac
fi
echo boot "$id"
echo up "$(cut -d. -f1 /proc/uptime)"
awk '/^MemTotal:/{print "ram",$2} /^(MemAvailable|SwapFree|SwapTotal):/{print "vm."$1,$2}' /proc/meminfo
awk '/^(pgscan_direct|pgmajfault|pswpin|pswpout|oom_kill|compact_stall|workingset_refault_file) /{print "count.vm."$1,$2}' /proc/vmstat
awk '$3=="sda"{print "count.ufs.reads",$4;print "count.ufs.writes",$8;print "count.ufs.io_ms",$13}' /proc/diskstats
awk 'NF==1{print "vm.watermark_scale_factor",$1}' /proc/sys/vm/watermark_scale_factor 2>/dev/null
awk 'NF==1{print "zram.size",$1}' /sys/block/zram0/disksize 2>/dev/null
awk 'NF>=3{print "zram.original",$1;print "zram.compressed",$2;print "zram.used",$3}' /sys/block/zram0/mm_stat 2>/dev/null
num(){ v=$(cat "$2" 2>/dev/null) && echo "$1 $v"; }
for k in temp capacity charge_counter current_now voltage_now; do num "battery.$k" "/sys/class/power_supply/battery/$k"; done
num battery.usb /sys/class/power_supply/usb/online
for k in success fail failed_freeze failed_suspend; do num "count.suspend.$k" "/sys/power/suspend_stats/$k"; done
for d in /sys/class/thermal/thermal_zone*; do
 k=$(cat "$d/type" 2>/dev/null) || continue
 case "$k" in *gpu*|*skin*|*battery*|*cpu*|*soc*) num "thermal.${d##*/}.$k" "$d/temp";; esac
done
for d in /sys/class/net/wlan* /sys/class/net/rmnet_data*; do
 for k in rx_bytes tx_bytes rx_errors tx_errors; do num "count.net.${d##*/}.$k" "$d/statistics/$k"; done
done
for d in /sys/class/backlight/*; do num "panel.${d##*/}" "$d/actual_brightness"; done
num gpu.hz /sys/class/kgsl/kgsl-3d0/gpuclk
for c in /sys/devices/system/cpu/cpu[0-9]; do
 for p in "$c"/cpuidle/state*; do num "count.idle.${c##*/}.${p##*/}" "$p/time"; done
done
for d in /sys/bus/platform/devices/* /sys/bus/pci/devices/*; do
 case "${d##*/}" in *kgsl*|*vidc*|*cam*|*wlan*|*cnss*|*ufs*|*audio*|*usb*|*goodix*|*adsp*|*lpass*|*venus*|*ipa*|0000:*)
 for k in runtime_active_time runtime_suspended_time; do num "count.pm.${d##*/}.$k" "$d/power/$k"; done;; esac
done
for d in /sys/devices/system/cpu/cpufreq/policy*; do
 for k in scaling_min_freq scaling_max_freq scaling_cur_freq; do num "cpu.${d##*/}.$k" "$d/$k"; done
 awk -v p="${d##*/}" 'NF==2{print "count.cpu."p".ticks."$1,$2}' "$d/stats/time_in_state" 2>/dev/null
done
for k in cpu io memory; do
 awk -v p="$k" '{for(i=2;i<=NF;i++) if($i~/^total=/){split($i,a,"=");print "count.psi."p"."$1".us",a[2]}}' /proc/pressure/$k 2>/dev/null
done
awk '/^(intr|ctxt|processes) /{print "count.irq."$1,$2}' /proc/stat 2>/dev/null
awk '/^(pgscan_kswapd|pgsteal_kswapd|pgsteal_direct|allocstall_normal|allocstall_movable|pgactivate|pgdeactivate|compact_success|compact_fail) /{print "count.vm."$1,$2}' /proc/vmstat 2>/dev/null
for d in /sys/class/wakeup/wakeup*; do
 for k in event_count wakeup_count total_time_ms; do num "count.wake.${d##*/}.$k" "$d/$k"; done
done
for d in /sys/class/devfreq/*; do
 case "${d##*/}" in *vidc*|*venus*|*video*) num "video.${d##*/}.hz" "$d/cur_freq";; esac
done
dumpsys batterystats --checkin 2>/dev/null | awk -F, '$2==0 && $3=="l" && $4=="bt" && $8~/^[0-9]+$/ && $9~/^[0-9]+$/ {print "count.elapsed",$8;print "count.awake",$9;print "epoch",$10}'
echo end 1
