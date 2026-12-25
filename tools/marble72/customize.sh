#!/system/bin/sh
locale=$(getprop persist.sys.locale 2>/dev/null || :)
msg(){ case "$locale" in ru*) echo "$1";;zh*) echo "$3";;*) echo "$2";;esac; }
ui_print "Marble 72 • WALT + Adreno"
set -- /sys/module/*/parameters/marble_profile
[ "$#" -eq 2 ] || abort "$(msg 'Не найдены оба параметра Marble 72. Сначала загрузите совместимое ядро.' 'Both Marble 72 drivers are required.' '需要两个 Marble 72 驱动，请先启动兼容内核。')"
for f in "$@"; do
  [ -r "$f" ] && [ -w "$f" ] || abort "$(msg 'Нет доступа к параметрам ядра' 'Cannot access kernel parameters' '无法访问内核参数')"
done
set_perm "$MODPATH/control" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
ui_print "$(msg 'После перезагрузки откройте WebUI. По умолчанию Balanced.' 'Reboot, then open WebUI. Default profile is Balanced.' '重启后打开 WebUI。默认为均衡模式。')"
old=/data/adb/modules/marble71_profiles
if [ "$old" != "$MODPATH" ] && [ -d "$old" ]; then
 umask 077
 if [ -f "$old/choice" ] && [ ! -L "$old/choice" ]; then
  read -r n < "$old/choice"
  case "$n" in 0|1|2|3) echo "$n" > "$MODPATH/choice" || abort "$(msg 'Ошибка переноса профиля' 'Profile migration failed' '模式迁移失败')";; esac
 fi
 if [ -f "$old/rules" ] && [ ! -L "$old/rules" ]; then
  awk 'NF==2 && length($1)<=180 && $1~/^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/ && $2~/^[0-3]$/ {print $1,$2}' "$old/rules" > "$MODPATH/rules" || abort "$(msg 'Ошибка переноса правил' 'Rule migration failed' '规则迁移失败')"
 fi
 if [ -f "$old/auto" ] && [ ! -L "$old/auto" ]; then
  touch "$MODPATH/auto" || abort "$(msg 'Ошибка переноса автоматики' 'Automation migration failed' '自动切换设置迁移失败')"
 fi
 ui_print "$(msg 'Перенесены доступные настройки предыдущей версии.' 'Available settings migrated.' '已迁移可用设置。')"
fi
