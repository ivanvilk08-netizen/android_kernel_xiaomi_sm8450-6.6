from pathlib import Path
import tempfile,subprocess
def fn(s,sig):
    i=s.index(sig)
    return s[i:s.index('\n}',i)+2]+'\n'
def read(p): return Path(p).read_text()
w=read('src/kernel/sched/walt/boost.c')
d=read('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c')
u=read('src/drivers/usb/typec/ucsi/ucsi_qti_glink.c')
f=read('src/drivers/ufs/host/ufs-qcom.c')
v=read('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c')
c=r"""
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <stdint.h>
#include <stddef.h>
#include <string.h>
#define NO_BOOST 0
#define SCHED_BOOST_START 1
#define SCHED_BOOST_END 6
#define unlikely(x) (x)
static int walt_disabled,locked,transitions,sysctl_sched_boost;
static unsigned input_vote,sched_boost_type;
static void nop(void){}
struct sched_boost_data {int refcount; void (*enter)(void),(*exit)(void);};
static struct sched_boost_data sched_boosts[6];
#define mutex_lock(p) assert(!locked++)
#define mutex_unlock(p) assert(!--locked)
#define set_boost_policy(x) transitions++
#define trace_sched_set_boost(x)
#define READ_ONCE(v) (v)
#define WRITE_ONCE(v,x) ((v)=(x))
#define pr_debug(...)
#define pr_err(...)
#define complete(x) (++*(x))
#define atomic_set(p,v) (*(p)=(v))
#define atomic_read(p) (*(p))
struct ucsi_write_buf_resp_msg {unsigned ret_code;};
struct ucsi_dev {struct ucsi_write_buf_resp_msg rx_buf; int rx_valid,write_status,read_ack,write_ack;};
struct dsi_panel_mi {unsigned aod_als_ceiling,doze_lbm_dbv,aod_als_dbv,doze_active,doze_fallback_active;};
struct dsi_panel {struct dsi_panel_mi mi; int panel_of_node, active;};
#define DSI_PANEL_MI_DOZE_LBM 2
#define dsi_panel_mi_aod_als_active(p) ((p)->active)
#define of_property_read_bool(n,key) ((n)==1)
struct ufs_qcom_host {int therm_mitigation,monitor_enabled,num_reqs_threshold,cur_freq_vote;};
static int queued;
#define spin_lock_irqsave(l,f) do{(f)=1;assert(!locked++);}while(0)
#define spin_unlock_irqrestore(l,f) assert((f)&&!--locked)
#define queue_delayed_work(...) (queued=1)
"""
for sig in ['static int sched_effective_boost(', 'static void sched_boost_disable(', 'static void sched_boost_enable(', 'static void sched_boost_disable_all(', 'static void _sched_set_boost(', 'void walt_set_input_vote(']:
    c+=fn(w,sig)
c+=fn(u,'static int handle_ucsi_read_ack(')+fn(u,'static int handle_ucsi_write_ack(')
c+=fn(d,'static bool marble_skip_capped_backlight(')
c+=fn(f,'static void ufs_monitor_arm(')+fn(f,'static void ufs_monitor_enable(')
c+='static void rearm(struct ufs_qcom_host *host){\n'+fn(f,'static void ufs_qcom_cpufreq_dwork(').split('out:\n')[1]
c+="""
static int clock_test(unsigned freq,bool increment,bool decrement) {
 struct entry {unsigned clock_rate;} rates[]={{900},{600},{300}};
 struct dt {int allowed_clks_tbl_size;struct entry *allowed_clks_tbl;} dt={3,rates};
 struct core {struct dt *dt;} value={&dt},*core=&value;
 int i;unsigned rate=0;
"""+v.split('table rate >= requested rate')[1].split('*/',1)[1].split('core->power.clk_freq')[0]+r"""
 return rate;
}
int main(void){
 for(int i=0;i<6;i++) sched_boosts[i].enter=sched_boosts[i].exit=nop;
 for(int client=1;client<6;client++)for(int touch=1;touch<6;touch++){
  _sched_set_boost(client);
  walt_set_input_vote(touch);
  int n=transitions;walt_set_input_vote(touch);assert(transitions==n);
  assert(sched_boost_type==(client<touch?client:touch));
  walt_set_input_vote(0);assert(sched_boost_type==client&&sched_boosts[client].refcount==1);
  _sched_set_boost(-client);assert(!sched_boost_type);
  walt_set_input_vote(touch);_sched_set_boost(0);assert(!input_vote&&!sched_boost_type);
 }
 struct ucsi_dev dev={0};struct ucsi_write_buf_resp_msg r={1};
 assert(handle_ucsi_read_ack(&dev,&r,sizeof(r))<0&&!dev.rx_valid&&dev.read_ack==1);
 assert(handle_ucsi_write_ack(&dev,&r,0)<0&&dev.write_status==-EIO&&dev.write_ack==1);
 r.ret_code=0;
 assert(!handle_ucsi_read_ack(&dev,&r,sizeof(r))&&dev.rx_valid&&dev.read_ack==2);
 assert(!handle_ucsi_write_ack(&dev,&r,sizeof(r))&&!dev.write_status&&dev.write_ack==2);
 struct dsi_panel p={{4,10,4,2,0},1,1};
 assert(marble_skip_capped_backlight(&p));
 p.mi.aod_als_dbv=0;assert(!marble_skip_capped_backlight(&p));
 p.mi.aod_als_dbv=4;p.active=0;assert(!marble_skip_capped_backlight(&p));
 p.active=1;p.panel_of_node=0;assert(!marble_skip_capped_backlight(&p));
 for(int i=0;i<16;i++){
  struct ufs_qcom_host h={i&1,0,i&2,i&4};
  queued=0;ufs_monitor_enable(&h,!!(i&8));
  assert(queued==(!(i&1)&&(i&8)&&(i&6)));
  queued=0;rearm(&h);
  assert(queued==(!(i&1)&&(i&8)&&(i&6)));
  queued=0;ufs_monitor_enable(&h,false);ufs_monitor_arm(&h);assert(!queued);
 }
 assert(clock_test(901,false,true)==900&&clock_test(550,false,true)==300);
 assert(clock_test(550,true,false)==900&&clock_test(550,false,false)==600);
}
"""
with tempfile.TemporaryDirectory() as tmp:
    subprocess.run(['gcc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',tmp+'/test'],input=c,text=True,check=True)
    subprocess.run([tmp+'/test'],check=True)
print('92 passed WALT ownership, UCSI errors, AOD fallback, UFS idle gating and VIDC clock boundaries')
