from pathlib import Path
import tempfile,subprocess
def src(name):
 return Path(name).read_text()
def fn(s,sig):
 a=s.index(sig)
 return s[a:s.index('\n}',a)+2]
w=src('src/kernel/sched/walt/input-boost.c')
z=src('src/drivers/block/zram/zram_drv.c')
g=src('src/drivers/devfreq/governor_msm_adreno_tz.c')
m='modules/qcom/opensource/'
d=src(m+'display-drivers/msm/dsi/dsi_panel_mi.c')
k=src(m+'graphics-kernel/kgsl_pwrscale.c')
wifi=src(m+'wlan/qcacld-3.0/core/hdd/src/wlan_hdd_power.c')
t=src(m+'touch-drivers/goodix_berlin_driver/goodix_ts_core.c')
assert k.count('spin_lock(&marble_sample_lock)')==k.count('spin_unlock(&marble_sample_lock)')==4
assert fn(t,'static int goodix_ts_input_dev_config(').count('core_data->input_dev = NULL;')==2
body=r"""
#include <assert.h>
#include <stdint.h>
#include <limits.h>
#include <stdbool.h>
typedef uint64_t u64;
typedef int64_t s64;
typedef uint32_t u32;
#define clamp_t(t,x,l,h) ((x)<(t)(l)?(t)(l):((x)>(t)(h)?(t)(h):(x)))
#define READ_ONCE(x) (x)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*x))
static unsigned marble_profile;
#define GOODIX_MAX_TOUCH 10
#define min(x,y) ((x)<(y)?(x):(y))
#define swap(x,y) do {unsigned tmp=x;x=y;y=tmp;} while(0)
#define TS_TOUCH 1
#define mutex_lock(...)
#define mutex_unlock(...)
#define ts_debug(...)
#define input_report_abs(...)
#define input_report_key(d,k,v) (down=(v))
#define input_sync(d) (++syncs)
#define input_get_drvdata(d) (&core)
#define input_mt_is_active(s) (*(s))
#define input_mt_slot(d,i) (slot=(i))
#define input_mt_report_slot_state(d,t,v) (++calls, (d)->mt->slots[slot]=(v))
struct mt {int num_slots;bool slots[10];};
struct input_dev {struct mt *mt;};
struct goodix_ts_core {struct {struct {unsigned screen_max_x,screen_max_y;} other;} ic_info;struct {unsigned panel_max_x,panel_max_y;} board_data;} core;
struct goodix_touch_data {int touch_num;struct {unsigned status,x,y,w;} coords[10];};
static int slot,calls,down,syncs;
#define DSI_PANEL_MI_DOZE_OFF 0
#define DSI_PANEL_MI_DOZE_LBM 1
#define U16_MAX 65535
#define lockdep_assert_held(...)
struct dsi_panel_mi {u32 aod_als_ceiling,aod_als_dbv,doze_lbm_dbv,doze_active; bool doze_fallback_active;};
struct dsi_panel {struct dsi_panel_mi mi; int panel_of_node;};
static int active=1;
#define dsi_panel_mi_aod_als_supported(p) 1
#define dsi_panel_mi_aod_als_active(p) active
#define of_property_read_bool(n,key) ((n)==1)
#define dsi_panel_mi_apply_doze(...) 42
"""
body+='\n'.join([fn(t,'static unsigned int goodix_axis76('),fn(t,'static void goodix_ts_report_finger('),fn(g,'static unsigned int marble_idle_us('),fn(k,'static int marble_bus_mod('),fn(d,'int dsi_panel_mi_aod_als_limit(')])
body+="""
int main(void){
 struct mt m={.num_slots=10};struct input_dev dev={&m};struct goodix_touch_data td={0};
 td.touch_num=1;td.coords[3].status=1;
 for(int i=0;i<120;i++)goodix_ts_report_finger(&dev,&td,false);
 assert(calls==120&&syncs==120&&down&&m.slots[3]);
 td.coords[9].status=1;td.touch_num++;
 goodix_ts_report_finger(&dev,&td,true);assert(calls==122&&m.slots[9]);
 td.coords[3].status=0;td.touch_num--;
 goodix_ts_report_finger(&dev,&td,true);assert(calls==124&&!m.slots[3]&&down);
 td.coords[9].status=0;td.touch_num--;
 goodix_ts_report_finger(&dev,&td,true);goodix_ts_report_finger(&dev,&td,false);
 assert(calls==125&&syncs==124&&!down&&!m.slots[9]);
 for(int b=0;b<=16;b++)for(int l=0;l<=b;l++)for(int h=b;h<=16;h++)
 for(int p=-20;p<=20;p++)for(int i=-1;i<=2;i++){
  int x=b+p+i;assert(b+marble_bus_mod(b,l,h,p,i)==(x<l?l:x>h?h:x));}
 assert(marble_bus_mod(1,0,9,INT_MIN,-1)==-1&&marble_bus_mod(1,0,9,INT_MAX,2)==8);
 int idle[]={25000,41667,66667,83334},work[]={33334,50000,66667,83334};
 for(marble_profile=0;marble_profile<4;marble_profile++){
 assert(marble_idle_us(0)==idle[marble_profile]);assert(marble_idle_us(1)==work[marble_profile]);}
 struct dsi_panel panel={{9,9,20,1,false},1};
 #define limit(x) dsi_panel_mi_aod_als_limit(&panel,x,true)
 assert(limit(8)==0); panel.panel_of_node=2;assert(limit(8)==42);
 panel.panel_of_node=1;panel.mi.doze_fallback_active=true;assert(limit(8)==42);
 panel.mi.doze_fallback_active=false;assert(limit(9)==42);assert(limit(9)==42);
 panel.mi.aod_als_dbv=10;assert(limit(9)==0);assert(limit(U16_MAX)==42);
 active=0;assert(limit(8)==0);active=1;assert(limit(8)==42);
}
"""
with tempfile.TemporaryDirectory() as tmp:
 subprocess.run(['cc','-std=gnu11','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',tmp+'/test'],input=body,text=True,check=True)
 subprocess.run([tmp+'/test'],check=True)
print('Goodix touch/release, bus vote bounds, idle thresholds and conditional AOD cap tests passed')
