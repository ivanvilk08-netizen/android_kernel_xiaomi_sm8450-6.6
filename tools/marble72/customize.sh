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
