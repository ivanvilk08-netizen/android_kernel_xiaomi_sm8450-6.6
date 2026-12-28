"""Compile the changed C functions with mocked panel, clock and workqueue."""
import subprocess, tempfile
from pathlib import Path
w=Path('src/kernel/sched/walt/input-boost.c').read_text()
d=Path('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c').read_text()
def fn(s,sig):
    i=s.rindex(sig)
    return s[i:s.index('\n}',i)+2]+'\n'
c=r"""
#include <assert.h>
#include <stdbool.h>
#include <linux/input.h>
typedef unsigned u32;
typedef long long s64;
struct dsi_panel_mi {
 unsigned last_bl_lvl,lhbm_nits,doze,gamma_pending,bl_on,dbv_skip[2],
 bl_sync_threshold,bl_sync,hbm_reg53,hbm_active,gamma_updated;
};
struct dsi_panel {struct dsi_panel_mi mi; struct {u32 bl_max_level;} bl_config;};
static int fail, writes, db;
#define DSI_ERR(...)
#define dsi_panel_mi_has_doze(p) 1
#define dsi_panel_mi_set_doze(p,v) ((void)0)
#define dsi_panel_mi_queue_dimming(p) ((void)0)
#define cancel_delayed_work(w) ((void)0)
#define dsi_panel_mi_tx_with_dbv(p,cmd,v) (writes++,db=(v),fail)
#define dsi_panel_tx_cmd_set(p,cmd) (writes++,fail)
#define marble_gamma_wait_us(f,e) 0
#define usleep_range(a,b) ((void)0)
static unsigned input,scheduled,removed,delay,sysctl_input_boost_ms=40;
static unsigned sysctl_sched_boost_on_input=1,sysctl_input_boost_freq[1]={100};
static bool sched_boost_active;
static s64 clock_us=200000,last_input_time;
struct work_struct {int x;};
struct input_handle {int x;};
struct cpu_sync {unsigned input_boost_min;} sync_info[1];
#define per_cpu(v,n) v[n]
#define marble_repeat_touch(a,b,c) false
#define marble_input_us() 150000
#define READ_ONCE(v) (v)
#define atomic64_read(p) (*(p))
#define ktime_get() clock_us
#define ktime_to_us(v) v
#define work_pending(p) 0
#define atomic64_cmpxchg(p,a,b) __sync_val_compare_and_swap(p,a,b)
#define queue_work(w,p) (++input)
#define queue_delayed_work(w,p,d) (delay=(d))
#define msecs_to_jiffies(d) (d)
#define cancel_delayed_work_sync(w) ((void)0)
#define for_each_possible_cpu(i) for(i=0;i<1;i++)
#define pr_debug(...)
#define pr_err(...)
static int sched_set_boost(unsigned b){scheduled++;return 0;}
#define min(a,b) ((a)<(b)?(a):(b))
#define update_policy_online() (clock_us+=cost)
#define do_input_boost_rem(w) (++removed)
static unsigned cost;
"""
for s,signatures in [(d,['static void dsi_panel_mi_update_gamma(', 'bool dsi_panel_mi_set_backlight(', 'void dsi_panel_mi_leave_hbm(']),(w,['static unsigned int marble_budget_ms(', 'static void do_input_boost(', 'static void inputboost_input_event('])]:
    c+=''.join(fn(s,sig) for sig in signatures)
c+="""
int main(void) {
 struct dsi_panel p={.mi={.hbm_reg53=1,.hbm_active=1},.bl_config={4095}};
 fail=1; dsi_panel_mi_leave_hbm(&p); assert(p.mi.hbm_active);
 fail=0; dsi_panel_mi_leave_hbm(&p); assert(!p.mi.hbm_active && db==2047);
 fail=1; dsi_panel_mi_update_gamma(&p); assert(p.mi.gamma_pending);
 fail=0; u32 v=200; dsi_panel_mi_set_backlight(&p,&v);
 assert(!p.mi.gamma_pending && p.mi.gamma_updated);
 p.mi.dbv_skip[0]=2100; p.mi.dbv_skip[1]=2120; v=2110;
 assert(dsi_panel_mi_set_backlight(&p,&v) && db==51);
 for(v=0;v<=4095;v++){
   u32 level=v; p.mi.hbm_active=v<=2047;
   assert(dsi_panel_mi_set_backlight(&p,&level));
   assert(db==((v>=2100 && v<=2120)?51:(int)(v%2048)));
 }
 inputboost_input_event(0,EV_ABS,ABS_MT_SLOT,1);
 inputboost_input_event(0,EV_ABS,ABS_MT_TOOL_TYPE,1);
 assert(!input);
 inputboost_input_event(0,EV_ABS,ABS_MT_TRACKING_ID,1);
 assert(input==1);
 cost=40000; do_input_boost(0); assert(removed==1 && !scheduled);
 last_input_time=clock_us; cost=1000; do_input_boost(0);
 assert(scheduled==1 && delay==39);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    exe=tmp+'/test'
    subprocess.run(['gcc','-Wall','-Werror','-std=gnu11','-x','c','-','-o',exe],input=c.encode(),check=True)
    subprocess.run([exe],check=True)
print('HBM, gamma retry, 4096 brightness levels, MT metadata and scheduler budget passed')
