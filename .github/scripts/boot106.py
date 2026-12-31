"""Marble 106: validate bootconfig and exercise the packaged shell decision."""
from pathlib import Path
import tempfile, subprocess

def patch(shell):
    pos=shell.index('# An explicit lock,')
    end=shell.index('serial=$(getprop ro.boot.serialno)',pos)
    guard=shell[pos:end]
    guard=guard.replace('test "$kernel_verified" = orange ||', 'test "$kernel_state:$kernel_verified" = unlocked:orange ||')
    new=r'''# Recovery can export a synthetic locked/green pair. Require both bootloader
# fields, the matching slot, no flash lock and no conflicting cmdline values.
if test "$flash_locked:$vbmeta_state:$prop_verified" = ":locked:green" &&
   test "$kernel_state:$kernel_verified" = "unlocked:orange"; then
    boot_slot=$(boot_field androidboot.slot_suffix) || fail "Invalid bootconfig slot"
    test "$boot_slot" = "$slot" || fail "Bootconfig slot mismatch"
    case "$kernel_flash" in ''|0) ;; *) fail "Kernel flash lock signal";; esac
    awk -v slot="$slot" '{
        for (i=1;i<=NF;i++) {
            k=$i; sub(/=.*/, "", k)
            if (k !~ /^androidboot\.(flash\.locked|vbmeta\.device_state|verifiedbootstate|slot_suffix)$/) continue
            if (++seen[k]>1 || ($i!="androidboot.flash.locked=0" &&
                $i!="androidboot.vbmeta.device_state=unlocked" &&
                $i!="androidboot.verifiedbootstate=orange" &&
                $i!=("androidboot.slot_suffix=" slot))) exit 1
        }
    }' /proc/cmdline || fail "Conflicting or unreadable kernel command line"
    ui "Recovery reports locked/green. Kernel bootconfig reports unlocked/orange on $slot."
else
''' + guard + 'fi\n'
    shell=shell[:pos]+new+shell[end:]
    block=shell[shell.index('boot_field()'):shell.index('serial=$(getprop ro.boot.serialno)')]
    with tempfile.TemporaryDirectory() as d:
        cfg=Path(d)/'bootconfig'
        cmd=Path(d)/'cmdline'
        script="""fail(){ echo "$1"; exit 33; }
ui(){ :; }
getprop(){ case "$1" in
ro.boot.flash.locked) echo "$F";;
ro.boot.vbmeta.device_state) echo "$P";;
ro.boot.verifiedbootstate) echo "$V";;
esac; }
slot=_a
"""+block.replace('/proc/bootconfig',str(cfg)).replace('/proc/cmdline',str(cmd))
        def test(ok,p='locked',v='green',f='',k='unlocked',b='orange',s='_a',x='',extra='',line='bootconfig'):
            cmd.write_text(line+'\n')
            cfg.write_text(''.join(f'androidboot.{key} = "{value}"\n' for key,value in
                [('vbmeta.device_state',k),('verifiedbootstate',b),('slot_suffix',s),('flash.locked',x)] if value)+extra)
            r=subprocess.run(['sh'],input=script,text=True,capture_output=True,
                env={'P':p,'V':v,'F':f,'PATH':'/usr/bin:/bin'})
            assert r.returncode==(0 if ok else 33),(r.stdout,r.stderr,p,v,f,k,b,s,x)
        test(True)
        test(True,p='unlocked',v='orange',f='0')
        test(True,p='',v='')
        for kw in [dict(k='locked'),dict(b='green'),dict(k=''),dict(b=''),dict(s='_b'),
                   dict(s=''),dict(f='1'),dict(x='1'),dict(k='locked',b='green'),
                   dict(extra='androidboot.vbmeta.device_state = "locked"\n'),
                   dict(line='androidboot.flash.locked=1'),dict(line='androidboot.verifiedbootstate=green'),
                   dict(p='',v='',k='',b=''),dict(p='',v='',k='')]:
            test(False,**kw)
    print('Boot state tests passed: 3 positive, 14 negative')
    return shell
