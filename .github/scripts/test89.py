"""Run extracted functions, including the actual ceiling and mode selection paths."""
import subprocess,tempfile
from pathlib import Path
w=Path('src/kernel/sched/walt/input-boost.c').read_text()
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c').read_text()
d=Path('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c').read_text()
t=Path('modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_core.c').read_text()
def fn(s,sig):
 i=s.rindex(sig)
 return s[i:s.index('\n}',i)+2]+'\n'
c=r"""
#include <linux/input.h>
#include <stdbool.h>
#include <assert.h>
#include <stdint.h>
#include <string.h>
typedef unsigned u32;
typedef uint64_t u64;
#define U16_MAX 65535
#define READ_ONCE(v) (v)
#define WRITE_ONCE(k,v) ((k)=(v))
#define atomic_read(p) (*(p))
#define test_bit(bit,v) (v)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*x))
#define do_div(x,n) ((x)/=(n))
struct input_dev{bool propbit,absbit;};
static unsigned marble_profile;
struct dsi_panel_mi { unsigned doze_request,last_bl_lvl,doze_hbm_threshold,doze_active,
 aod_als_ceiling,aod_als_dbv,doze_lbm_dbv,doze_hbm_dbv,doze_fallback_active; };
struct dsi_panel {struct dsi_panel_mi mi; int panel_of_node;};
enum dsi_panel_mi_doze {DSI_PANEL_MI_DOZE_OFF,DSI_PANEL_MI_DOZE_HBM,DSI_PANEL_MI_DOZE_LBM};
static int active=1,calls;
#define lockdep_assert_held(x) ((void)0)
#define dsi_panel_mi_aod_als_supported(x) 1
#define dsi_panel_mi_aod_als_active(x) active
#define of_property_read_bool(n,key) ((n)==2 || !strcmp(key,"mi,doze-dbv-cache"))
"""
c+=fn(g,'static unsigned int marble_idle_us(')+fn(w,'static bool marble_repeat_touch(')
c+=fn(d,'static enum dsi_panel_mi_doze dsi_panel_mi_doze_target(')
a=d.index('	if (track_dbv && !fallback && target')
c+="""
static int dsi_panel_mi_apply_doze(struct dsi_panel *panel, enum dsi_panel_mi_doze target,bool fallback,bool leave){
 struct dsi_panel_mi *mi=&panel->mi;
 bool track_dbv=true,use_capped_dbv=false;
 u32 dbv=0; calls++;
"""+d[a:d.index('	if (!use_capped_dbv && target',a)].replace('panel->cur_mode->timing.refresh_rate','30').replace('panel->cur_mode','1')+"""
 mi->doze_active=target;
 mi->aod_als_dbv=use_capped_dbv?dbv+1:0;
 return 0;
}
"""+fn(d,'int dsi_panel_mi_aod_als_limit(')
c+="""
struct device {int suspended, high_report_rate;};
static int writes;
static void rate(struct device *ts_core,int value){
"""+t.split('case TOUCH_MODE_REPORT_RATE:')[1].split('goto exit;')[0].split('return -EAGAIN;')[1].replace('ts_core->hw_ops->switch_report_rate(ts_core, value != 0);','writes++;')+"""
}
static u64 scaled(u64 b,unsigned mod){
 struct stats {u64 busy_time;} sample={b},*stats=&sample;
 struct priv {unsigned mod_percent;} mode={mod}, *priv=&mode;
 u64 busy_time; unsigned scale;
"""+g.split('/* Update gpu busy time as per mod_percent */')[1].split('/* busy_time should')[0]+"""
 return busy_time;
}
int main(void){
 struct device dev={1,0};
 rate(&dev,1); assert(!writes && dev.high_report_rate);
 rate(&dev,0); assert(!writes && !dev.high_report_rate);
 dev.suspended=0; rate(&dev,1); assert(writes==1);
 struct input_dev direct={1,1},pad={0,1};
 for(marble_profile=0;marble_profile<4;marble_profile++){
  assert(marble_repeat_touch(&direct,EV_ABS,ABS_MT_PRESSURE));
  assert(!marble_repeat_touch(&pad,EV_ABS,ABS_MT_PRESSURE));
  assert(!marble_repeat_touch(&direct,EV_ABS,ABS_MT_TRACKING_ID));
  assert(marble_repeat_touch(&direct,EV_ABS,ABS_MT_POSITION_X)==(marble_profile<2));
  assert(marble_idle_us(0,marble_profile)<=marble_idle_us(1,marble_profile));
 }
 for(unsigned i=10;i<=1000;i++)
  for(u64 b=0;b<=10000;b++) assert(scaled(b,i)==b*i/100);
 struct dsi_panel p={.mi={.doze_active=1,.doze_request=1,.doze_lbm_dbv=10,.doze_hbm_dbv=100},.panel_of_node=2};
 #define cap(c) dsi_panel_mi_aod_als_limit(&p,c,true)
 cap(3);assert(p.mi.doze_active==2 && p.mi.aod_als_dbv==4);
 cap(3);assert(calls==1);
 cap(99);assert(p.mi.doze_active==2);
 cap(100);assert(p.mi.doze_active==1);
 cap(1);p.mi.doze_request=2;cap(U16_MAX);assert(p.mi.doze_active==2);
 p.mi.doze_request=1;p.panel_of_node=1;cap(U16_MAX);assert(p.mi.doze_active==2);
 active=0;int last=calls;cap(4);assert(calls==last);
}
"""
with tempfile.TemporaryDirectory() as tmp:
 exe=tmp+'/test'
 subprocess.run(['gcc','-std=gnu11','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',exe],input=c.encode(),check=True)
 subprocess.run([exe],check=True)
print('89 passed: report rate, WALT, GPU arithmetic, capped AOD and legacy panel fallback')
