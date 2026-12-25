import tempfile,shutil,subprocess,os
from pathlib import Path

with tempfile.TemporaryDirectory() as td:
 root=Path(td)/"module"
 shutil.copytree("m72",root)
 ctrl=root/'control'
 ctrl.write_text(ctrl.read_text().replace('/data/adb/modules/marble71_profiles',str(root)).replace('/sys/module/','./fake/').replace('$(id -u)','0').replace('/system/bin/sh','/bin/sh'))
 files=[]
 for name in ('gpu','walt'):
  f=root/'fake'/name/'parameters/marble_profile'
  f.parent.mkdir(parents=True)
  f.write_text('1\n')
  files.append(f)
 def call(arg,good=True):
  p=subprocess.run(['sh',ctrl,arg],text=True,capture_output=True)
  assert (p.returncode==0)==good,(arg,p)
  return p.stdout.strip()
 for n in '2301':
  print(call('next'))
  assert call('status').startswith(f'{n} {n} {n} ')
 call('3')
 for f in files:f.write_text('1')
 call('restore');assert call('status')=='3 3 3 0'
 call('invalid',False)
 files[1].unlink()
 call('2',False);assert files[0].read_text().strip()=='3'
 files[1].write_text('3')
 before=ctrl.read_text()
 ctrl.write_text(before.replace('echo "$op" > "$b"', 'false'))
 call('0',False);assert call('status')=='3 3 3 0'
 ctrl.write_text(before)
 print("restore, missing driver and failed write rollback OK")
 def extra(*args):
  return subprocess.check_output(['sh',ctrl,*args],text=True).strip()
 (root/'auto').touch()
 extra('rule','3','org.demo.game')
 extra('tick','0')
 assert call('status')=='0 0 3 0'
 assert 'org.demo.game 3' in call('info')
 extra('rule','del','org.demo.game')
 assert 'org.demo' not in call('info')
 call('off')
 assert call('status')=='1 1 1 0' and not (root/'auto').exists()
 ctrl.write_text(before.replace('settings --user current get system screen_brightness_mode','cat light').replace('settings --user current put system screen_brightness_mode "$n"','echo "$n" > light'))
 call('sun');assert call('info')=='manual 1'
 call('manual');assert call('info')=='manual 0'
 worker=(root/'worker').read_text().replace('/sys/module/', './fake/').replace('/data/adb/modules/marble71_profiles',str(root)).replace('/system/bin/sh','/bin/sh').replace('sleep "$delay"','break').replace('timeout 3 dumpsys power','echo "  mWakefulness=$POWER"').replace('timeout 3 dumpsys window windows', 'echo "mCurrentFocus=Window{123 u0 $APP/.Activity}"')
 (root/'auto').touch()
 extra('rule','3','org.demo.game')
 for power,app,mode in [('Awake','org.demo.game','3'),('Awake','org.test','1'),('Dozing','org.demo.game','0'),('Asleep','org.test','0')]:
  subprocess.run(['sh','-c',worker],check=True,env=dict(os.environ,POWER=power,APP=app))
  assert call("status").split()[0]==mode
 call('off')
 print('App match, screen transitions and system auto brightness mock passed')
 ctrl.write_text(ctrl.read_text().replace('/proc/sys/vm/swappiness','./vm').replace('/proc/sys/kernel/random/boot_id','./boot').replace('/proc/swaps','./swaps').replace('/proc/meminfo','./raminfo'))
 (root/'boot').write_text('boot1\n')
 vm=root/'vm'
 vm.write_text('60\n')
 z='Filename Type Size Used Priority\n/dev/block/zram0 partition 2000000 1 1\n'
 (root/'swaps').write_text(z)
 for total,tier,target in [(11200000,12,80),(7590000,8,100)]:
  (root/'raminfo').write_text(f'MemTotal: {total} kB\n')
  assert call('ram')==f'{tier} 60 {target} zram -',call('ram')
  call('ramapply');call('ramapply')
  assert vm.read_text().strip()==str(target)
  call('ramreset')
  assert vm.read_text()=='60\n'
 (root/'swaps').write_text(z+'/data/swap file 100000 0 0\n')
 call('ramapply',False)
 assert vm.read_text()=='60\n'
 (root/'swaps').write_text(z)
 call('ramapply')
 (root/'boot').write_text('boot2\n')
 call('ramreset',False)
 vm.write_text('60\n')
 print('RAM tiers, mixed swap, reboot and rollback passed')
 subprocess.run(['node' ,'ui72.js',str(ctrl)],check=True)
 call("1")
 extra("rule","3","org.demo.game")
 (root/'auto').touch()
 trace=worker.replace('matches ||','matches && break; echo changed >> trace;')
 env=dict(os.environ,POWER='Awake',APP='org.demo.game')
 for _ in range(3):subprocess.run(['sh','-c',trace],check=True,env=env)
 assert (root/'trace').read_text()=='changed\n'
 files[0].write_text('0\n')
 subprocess.run(['sh','-c',trace],check=True,env=env)
 assert (root/'trace').read_text()=='changed\nchanged\n'
 assert call('status').startswith('3 3 1 ')
 (root/'.profile-lock').mkdir()
 call('sample');call('audit');call('info');call('0',False)
 (root/'.profile-lock').rmdir()
 dest=Path(td)/'dest'
 dest.mkdir()
 (root/'rules').write_text('org.demo.game 3\nbad 1\nevil.test 5\na.b 1 extra\n')
 installer=(root/'customize.sh').read_text().replace('/data/adb/modules/marble71_profiles',str(root)).replace('/sys/module/',str(root)+'/fake/')
 subprocess.run(['sh','-c','ui_print(){ :; }; abort(){ exit 1; }; set_perm(){ :; }; '+installer],check=True,env=dict(os.environ,MODPATH=str(dest)))
 assert (dest/'choice').read_text().strip()=='1' and (dest/'auto').exists()
 assert (dest/'rules').read_text()=='org.demo.game 3\n'
 print('Idle skip, drift correction, concurrent reads and validated upgrade passed')
