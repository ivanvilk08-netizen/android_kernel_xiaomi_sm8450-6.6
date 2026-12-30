# Read-only ADB diagnostics. Windows PowerShell 5.1 or PowerShell 7.
param([switch]$SelfTest, [ValidateSet('video','sleep','memory','camera','network','touch','charging','scroll','storage','audio','bluetooth','unlock')][string]$Scenario='video')
$ErrorActionPreference='Stop'
function Convert-MarbleSample([string[]]$Lines) {
    $values=@{}
    foreach ($line in $Lines) {
        if ($line -match '^([a-zA-Z0-9._:-]+) +([^ ]+)$') {
            $key=$Matches[1]
            $value=$Matches[2]
            if ($key -in @('kernel','rom','boot')) { $values[$key]=$value }
            elseif ($value -match '^-?[0-9]+$') { $values[$key]=[long]$value }
        }
    }
    if ($values.end -ne 1 -or !$values.kernel -or !$values.ram -or !$values.up) {throw 'Incomplete snapshot'}
    return $values
}
function Compare-MarbleSample($First,$Last) {
    if (!$First.boot -or $First.boot -ne $Last.boot -or $First.kernel -ne $Last.kernel -or
        $First.ram -ne $Last.ram -or $First.rom -ne $Last.rom -or $Last.up -le $First.up) {
        throw 'Missing boot identity, changed boot or invalid interval'
    }
    $delta=@{}
    $reset=@()
    $missing=@()
    $gauges=@{}
    foreach ($key in (@($First.Keys)+@($Last.Keys) | Sort-Object -Unique)) {
        if ($key -in @('kernel','rom','ram','up','end','boot')) {continue}
        if (!$First.ContainsKey($key) -or !$Last.ContainsKey($key)) { $missing+=$key; continue }
        if ($key.StartsWith('count.')) {
            if ($Last[$key] -lt $First[$key]) {$reset+=$key}
            else {$delta[$key]=$Last[$key]-$First[$key]}
        } else {$gauges[$key]=@($First[$key],$Last[$key])}
    }
    $class='unknown'
    if ($First.ram -ge 6*1048576 -and $First.ram -lt 9*1048576) {$class='8GB-estimate'}
    if ($First.ram -ge 10*1048576 -and $First.ram -lt 13*1048576) {$class='12GB-estimate'}
    $coverage=@{}
    foreach ($group in 'suspend','vm','ufs','net','battery','thermal','gpu','idle','panel','pm','zram','cpu','psi','irq','video','wake') {
        $coverage[$group]=@((@($delta.Keys)+@($gauges.Keys)) | Where-Object {$_ -like "$group.*" -or $_ -like "count.$group.*"}).Count
    }
    return [ordered]@{scenario=$Scenario;kernel=$First.kernel;rom=$First.rom;seconds=$Last.up-$First.up
        ram_kib=$First.ram;ram_class=$class;available_metrics=$coverage;deltas=$delta;before_after=$gauges
        counters_reset=$reset;missing_in_one=$missing}
}
if ($SelfTest) {
    $a=Convert-MarbleSample @('kernel k','rom r','boot abc','ram 7380000','up 5','count.ufs.reads 10','count.vm.x 9','battery.temp 320','end 1')
    $a['count.psi.memory.some.us']=100
    $a['vm.watermark_scale_factor']=15
    $b=$a.Clone()
    $b['count.psi.memory.some.us']=330
    $b['vm.watermark_scale_factor']=10
    $b.up=15
    $b['count.vm.x']=4
    $b['count.ufs.reads']=13
    $b.Remove('battery.temp')
    $r=Compare-MarbleSample $a $b
    if ($r.seconds -ne 10 -or $r.ram_class -ne '8GB-estimate' -or $r.deltas['count.ufs.reads'] -ne 3 -or
        $r.counters_reset.Count -ne 1 -or $r.missing_in_one.Count -ne 1 -or $r.available_metrics.ufs -ne 1) {throw 'Counter test'}
    if ($r.deltas['count.psi.memory.some.us'] -ne 230 -or $r.before_after['vm.watermark_scale_factor'][0] -ne 15 -or $r.before_after['vm.watermark_scale_factor'][1] -ne 10) {throw 'Memory counters'}
    $a.ram=11500000
    $b.ram=$a.ram
    if ((Compare-MarbleSample $a $b).ram_class -ne '12GB-estimate') {throw 'RAM test'}
    $b.boot='def'
    $rejected=$false
    try {Compare-MarbleSample $a $b} catch {$rejected=$true}
    if (!$rejected) {throw 'Boot test'}
    Write-Output 'Marble sample tests passed'
    exit 0
}
$adbTool=if (Test-Path -LiteralPath '.\adb.exe') {(Resolve-Path '.\adb.exe').Path} else {(Get-Command adb -CommandType Application).Source}
function Get-MarbleSample {
    $scriptText=@'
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
echo end 1
'@
    $raw=$scriptText.Replace("`r","") | & $adbTool shell sh -s
    if ($LASTEXITCODE -ne 0) {throw 'ADB failed. Check device, authorization and boot identity.'}
    return Convert-MarbleSample $raw
}
$before=Get-MarbleSample
Read-Host "Run $Scenario now. Reconnect the same phone if needed, then press Enter" | Out-Null
$after=Get-MarbleSample
$report=Compare-MarbleSample $before $after
$path="Marble106-$Scenario-$(Get-Date -Format yyyyMMdd-HHmmss).json"
$report | ConvertTo-Json -Depth 6 | Out-File -Encoding utf8 -NoClobber -FilePath $path
Write-Output "Saved $path"
