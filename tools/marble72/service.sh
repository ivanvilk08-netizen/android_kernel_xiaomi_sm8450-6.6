#!/system/bin/sh
cd /data/adb/modules/marble71_profiles || exit 1
rmdir .profile-lock .worker 2>/dev/null || :
for n in $(seq 1 90); do
 [ ! -e disable ] && [ ! -e remove ] || exit 0
 if [ "$(getprop sys.boot_completed)" = 1 ]; then
  if [ -f auto ]; then exec /system/bin/sh ./worker; fi
  /system/bin/sh ./control restore >boot.log 2>&1 && exit 0
 fi
 sleep 2
done
exit 1
