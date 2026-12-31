"""Apply to extracted installer sources BEFORE the launcher digest is produced."""
from pathlib import Path
import hashlib
import sys
import subprocess

def once(s, old, new):
    if s.count(old)!=1:
        raise ValueError('Unexpected installer source: '+old[:60])
    return s.replace(old,new)

def apply(root):
    shell=root/'install.sh'
    py=root/'stage/stage.py'
    if hashlib.sha256(shell.read_bytes()).hexdigest() not in {
        '3312351fdb9cafee3277d74e528b5e25717bb508e0d623b63e11f1599c4e21d5',
        '2fd2688c1017c0267a86af44400d5a3eccd544f4567bccf36d78edee344262bd'}:
        raise ValueError('Unsupported install.sh')
    script=shell.read_text()
    start=script.index('    ui "Выберите кнопками громкости')
    stop=script.index('    for name in $parts $fixed; do',start)
    prompt=script[start:stop]
    script=once(script,prompt,'')
    script=once(script,'staged_mode=$(marble-python "$WORK/stage/stage.py" "$ZIPFILE" "$variant"',
                'staged_mode=$(marble-python "$WORK/stage/stage.py" "$ZIPFILE" inspect')
    script=once(script,'    case "$staged_mode" in', '''    case "$staged_mode" in
        full|overwrite|overwrite-vendor) ;;
        *) fail "Unexpected installer inspection result";;
    esac
'''+prompt+'    case "$staged_mode" in')
    code=py.read_text()
    if 'ext106.preflight(source, limits)' not in code:
        raise ValueError('Apply EXT4 extension first')
    code=once(code,'parser.add_argument("variant", choices=("rootless", "nova"))',
              'parser.add_argument("variant", choices=("rootless", "nova", "inspect"))')
    code=once(code,'    args = parser.parse_args()', '''    args = parser.parse_args()
    if args.variant == "inspect" and not args.inspect:
        parser.error("inspection cannot stage images")''')
    code=once(code,'        if not profiled_disabled and not replace_module_sets:', '''        if replace_module_sets and not already_disabled and name == "vendor_boot":
            try:
                guard_old_image(source[name], descriptors[0])
            except ValueError as error:
                errors.append(str(error))
        if not profiled_disabled and not replace_module_sets:''')
    i=code.index('        errors.append(f"Rebuilding vendor requires')
    j=code.index('    profiled_disabled =',i)
    code=once(code,code[i:j],'''        errors.append(f"AVB flags={hdr.flags:#x}: no supported signed vendor migration. "
                      "This installer requires existing vbmeta flags 0x2 or 0x3. "
                      "0x1 disables hashtrees only. No partitions changed. No backup created.")
''')
    compile(code,str(py),'exec')
    subprocess.run(['sh','-n'],input=script,text=True,check=True)
    py.write_text(code)
    shell.write_text(script)

if __name__=='__main__':
    apply(Path(sys.argv[1]))
