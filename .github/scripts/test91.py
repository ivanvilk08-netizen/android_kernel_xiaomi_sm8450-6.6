from pathlib import Path
import tempfile, subprocess
def fn(s,sig):
    i=s.index(sig)
    return s[i:s.index('\n}',i)+2]+'\n'
w=Path('src/kernel/sched/walt/walt_rt.c').read_text()
d=Path('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c').read_text()
u=Path('src/drivers/usb/typec/ucsi/ucsi_qti_glink.c').read_text()
f=Path('src/drivers/ufs/host/ufs-qcom.c').read_text()
c=r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stddef.h>
#include <stdint.h>
typedef unsigned u32;
struct task_struct {int prio,rt;unsigned lo,hi;};
struct rq {struct task_struct *curr;struct {struct {int next;} highest_prio;int rt_nr_running;} rt;};
#define READ_ONCE(v) (v)
#define rt_task(t) ((t)->rt)
#define uclamp_eff_value(p,v) ((v)?(p)->hi:(p)->lo)
#define UCLAMP_MIN 0
#define UCLAMP_MAX 1
#define min(x,y) ((x)<(y)?(x):(y))
#define capacity_orig_of(cpu) (cpu)
struct dsi_panel_mi {u32 doze,doze_request,doze_active,doze_fallback_active,aod_als_ceiling,doze_lbm_dbv,aod_als_dbv;};
struct dsi_panel {struct dsi_panel_mi mi; int power_mode,panel_of_node;};
#define lockdep_assert_held(x)
#define DSI_PANEL_MI_DOZE_LBM 2
#define SDE_MODE_DPMS_LP1 1
#define SDE_MODE_DPMS_LP2 2
#define dsi_panel_mi_aod_als_supported(p) 1
#define dsi_panel_mi_aod_als_active(p) ((p)->mi.doze)
#define of_property_read_bool(n,key) ((n)==2)
static int calls;
#define dsi_panel_mi_set_doze(p,v) (++calls,0)
struct work_struct {int pending;};
struct ucsi {int destroyed;};
struct ucsi_dev {struct ucsi *ucsi;int lifecycle_lock,state_lock,stopping,state;struct work_struct setup_work,notify_work,unregister_work;};
#define container_of(w,t,n) ((t*)((char*)(w)-offsetof(t,n)))
#define mutex_lock(p) assert(!(*(p))++)
#define mutex_unlock(p) assert(!--(*(p)))
#define atomic_set(p,v) (*(p)=(v))
#define PMIC_GLINK_STATE_DOWN 0
#define ucsi_unregister(p) assert(!(p)->destroyed)
#define ucsi_destroy(p) ((p)->destroyed++)
#define cancel_work_sync(p) ((p)->pending=0)
#define ucsi_qti_clean_notification(u) assert(!(u)->notify_work.pending)
"""
for sig in ['static inline unsigned long walt_rt_task_uclamp_min(', 'static inline bool walt_rt_task_fits_capacity(', 'static inline bool walt_should_honor_rt_sync(']:
    c+=fn(w,sig)
c+=fn(d,'int dsi_panel_mi_request_doze(')
c+=fn(u,'static void ucsi_qti_unregister_work(')+fn(u,'static void ucsi_qti_stop(')
assert 'if (!val)' in fn(f,'static ssize_t boost_monitor_timer_ms_store(')
assert '(!cur_thres || cur_thres < READ_ONCE(host->min_boost_thres))' in f
c+=r"""
int main(void){
 struct task_struct t={10,1,700,600},other={12,1};
 struct rq r={.curr=&other,.rt.highest_prio.next=15};
 assert(walt_rt_task_fits_capacity(&t,600) && !walt_rt_task_fits_capacity(&t,599));
 assert(!walt_should_honor_rt_sync(&r,&t,true));
 other.rt=0;assert(walt_should_honor_rt_sync(&r,&t,true));
 r.rt.rt_nr_running=3;assert(!walt_should_honor_rt_sync(&r,&t,true));
 struct dsi_panel p={.mi={1,0,2,0,5,10,5},.panel_of_node=2};
 assert(!dsi_panel_mi_request_doze(&p,1) && p.mi.doze_request==1 && !calls);
 p.mi.aod_als_dbv=0;assert(!dsi_panel_mi_request_doze(&p,1) && calls==1);
 p.mi.aod_als_dbv=5;p.mi.doze_fallback_active=1;assert(!dsi_panel_mi_request_doze(&p,1)&&calls==2);
 p.mi.doze_fallback_active=0;p.panel_of_node=1;assert(!dsi_panel_mi_request_doze(&p,2)&&calls==3);
 assert(dsi_panel_mi_request_doze(&p,3)==-EINVAL);
 for(int i=0;i<16;i++){
  struct ucsi controller={0};
  struct ucsi_dev dev={.ucsi=i&1?&controller:NULL,.setup_work={i&2},.notify_work={i&4},.unregister_work={i&8}};
  ucsi_qti_stop(&dev);ucsi_qti_stop(&dev);
  assert(!dev.ucsi && dev.stopping && !dev.setup_work.pending && !dev.unregister_work.pending && controller.destroyed==(i&1));
 }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['gcc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',tmp+'/test'],input=c,text=True,check=True)
    subprocess.run([tmp+'/test'],check=True)
print('91 passed RT capacity and sync, AOD opt-in, invalid cache and fallback, UCSI teardown')
