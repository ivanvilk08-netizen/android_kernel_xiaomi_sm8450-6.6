"""Audit the native Marble overlay and its links to the two panels."""
from tree79 import props,num,sha,check
from pathlib import Path
import zipfile,sys
def inspect(f):
 t=props(f)
 goodix=check(f,2)
 root=t['']
 assert num(root['xiaomi,miboard-id'][1])==(15,0)
 assert num(root['qcom,msm-id'][1])==(591,65536)
 active=t['/fragment@33/__overlay__/mi_ts_active/config']
 sleep=t['/fragment@33/__overlay__/pmx_ts_int_suspend/ts_int_suspend/config']
 assert b'gpio21' in active['pins'][1].split(b'\0') and 'bias-pull-up' in active
 assert sleep['pins'][1]==b'gpio21\0' and 'bias-pull-down' in sleep
 assert num(active['drive-strength'][1])==(8,) and num(sleep['drive-strength'][1])==(2,)
 links=num(t['/fragment@91/__overlay__/m16t-touch@0']['panel'][1])
 for panel_id in ['36_02_0a','36_0d_0b']:
  prefix,=[p for p in t if p.startswith('/fragment') and p.endswith('m16t_'+panel_id+'_dsc_vid')]
  panel=t[prefix]
  native=panel_id=='36_0d_0b'
  assert ('mi,doze-dbv-cache' in panel)==native
  assert num(panel['qcom,dsi-supported-dfps-list'][1])==((60,120,90,30) if native else (60,120,90))
  if native:assert num(panel['mi,doze-cmd-fps'][1])==(30,)
  assert num(panel['phandle'][1])[0] in links
  assert num(panel['mi,panel-on-dimming-delay'][1])==(120,)
  assert num(panel['qcom,mdss-brightness-max-level'][1])==(4095,)
  timings=t[prefix+'/qcom,mdss-dsi-display-timings/timing@0']
  for axis,dim in zip('xy',('width','height')):
   assert num(timings['qcom,mdss-dsi-panel-'+dim][1])==num(goodix['goodix,panel-max-'+axis][1])
  assert num(timings['qcom,mdss-dsi-panel-framerate'][1])==(120,)
  print('Verified touch and display timing',panel_id)
with zipfile.ZipFile(sys.argv[1]) as z:
 f=z.read('hardware/marble.dtbo')[64:]
 inspect(f)
 offset=check(f,2)['interrupts'][0]+7
 try:inspect(f[:offset]+bytes([8])+f[offset+1:])
 except AssertionError:print('Incorrect IRQ mode rejected')
 else:raise ValueError('IRQ regression not detected')
