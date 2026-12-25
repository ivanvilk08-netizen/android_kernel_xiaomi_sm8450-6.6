#!/system/bin/sh
ui_print "Marble 72 • WALT + Adreno"
set -- /sys/module/*/parameters/marble_profile
[ "$#" -eq 2 ] || abort "Не найдены оба параметра Marble 72. Сначала загрузите совместимое ядро."
for f in "$@"; do
  [ -r "$f" ] && [ -w "$f" ] || abort "Нет доступа к параметрам ядра"
done
set_perm "$MODPATH/control" 0 0 0755
set_perm "$MODPATH/service.sh" 0 0 0755
set_perm "$MODPATH/action.sh" 0 0 0755
ui_print "После перезагрузки откройте WebUI. По умолчанию Balanced."
old=/data/adb/modules/marble71_profiles
if [ "$old" != "$MODPATH" ] && [ -d "$old" ]; then
 umask 077
 if [ -f "$old/choice" ] && [ ! -L "$old/choice" ]; then
  read -r n < "$old/choice"
  case "$n" in 0|1|2|3) echo "$n" > "$MODPATH/choice" || abort "Ошибка переноса профиля";; esac
 fi
 if [ -f "$old/rules" ] && [ ! -L "$old/rules" ]; then
  awk 'NF==2 && length($1)<=180 && $1~/^[A-Za-z][A-Za-z0-9_]*(\.[A-Za-z0-9_]+)+$/ && $2~/^[0-3]$/ {print $1,$2}' "$old/rules" > "$MODPATH/rules" || abort "Ошибка переноса правил"
 fi
 if [ -f "$old/auto" ] && [ ! -L "$old/auto" ]; then
  touch "$MODPATH/auto" || abort "Ошибка переноса автоматики"
 fi
 ui_print "Перенесены доступные настройки предыдущей версии."
fi
