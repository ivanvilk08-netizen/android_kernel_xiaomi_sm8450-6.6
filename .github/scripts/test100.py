"""Compile the edited functions with deterministic event and failure injection."""
import subprocess,tempfile
from pathlib import Path
def fn(path,sig):
    s=Path(path).read_text()
    i=s.rindex(sig)
    return s[i:s.index('\n}',i)+2]+'\n'
m='modules/qcom/opensource/'
d=m+'display-drivers/msm/dsi/dsi_panel_mi.c'
c=r'''
#include <stdint.h>
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
#include <stddef.h>
#include <sys/queue.h>
typedef unsigned u32;
typedef int s32;
typedef uint8_t u8;
struct sock {struct inet_connection_sock {u32 icsk_user_timeout,icsk_probes_tstamp;} i;};
#define inet_csk(sk) ((struct inet_connection_sock *)&(sk)->i)
#define msecs_to_jiffies(x) ((unsigned long)(x))
#define READ_ONCE(x) (x)
#define tcp_jiffies32 100U
#define unlikely(x) (x)
#define TCP_TIMEOUT_MIN 2
#define max_t(t,x,y) ((t)(x)>(t)(y)?(t)(x):(t)(y))
#define min_t(t,x,y) ((t)(x)<(t)(y)?(t)(x):(t)(y))
#define __ref
typedef unsigned cpumask_t;
struct drain_thread_data {cpumask_t cpus_to_drain;};
static struct drain_thread_data data;
static int locked,stop,sleeping,drains,sleeps;
#define raw_spin_lock_irqsave(l,f) do{(f)=1;assert(!locked++);}while(0)
#define raw_spin_unlock_irqrestore(l,f) assert((f)&&!--locked)
#define kthread_should_stop() stop
#define cpumask_empty(p) (!*(p))
#define cpumask_copy(p,q) (*(p)=*(q))
#define cpumask_clear(p) (*(p)=0)
#define set_current_state(x) do{assert(locked);sleeping=1;}while(0)
#define __set_current_state(x) (sleeping=0)
#define for_each_cpu(i,p) for(i=0;i<8;i++)if(*(p)&(1u<<i))
static void schedule(void){assert(!locked&&sleeping);if(++sleeps==1)data.cpus_to_drain=2;else stop=1;}
static void cpu_drain_rq(int cpu){assert(cpu==1&&!locked);if(++drains==1)data.cpus_to_drain=2;assert(drains<=2);}
#define ENOTSYNC 512
#define pr_err(...)
#define pr_err_ratelimited(...)
struct lpass_cdc_va_macro_priv {bool pre_dev_up;};
static int count,resume_err,votes,busy;
#define pm_runtime_resume_and_get(d) (resume_err?-EIO:(++count,0))
#define lpass_cdc_check_core_votes(d) votes
#define pm_runtime_mark_last_busy(d) (busy=1)
#define pm_runtime_put_autosuspend(d) do{assert(busy&&count==1);busy=0;count--;}while(0)
#define U16_MAX 65535
#define SDE_ATRACE_INT(...)
#define DSI_INFO(...)
#define DSI_ERR(...)
enum dsi_panel_mi_doze {DSI_PANEL_MI_DOZE_OFF,DSI_PANEL_MI_DOZE_HBM,DSI_PANEL_MI_DOZE_LBM};
enum dsi_cmd_set_type {DSI_CMD_SET_MI_DOZE_HBM,DSI_CMD_SET_MI_DOZE_LBM,DSI_CMD_SET_NOLP,DSI_CMD_SET_MI_DOZE_HBM_NOLP,DSI_CMD_SET_MI_DOZE_LBM_NOLP};
struct dsi_panel_mi {u32 doze_request,last_bl_lvl,doze_hbm_threshold,doze_active,
 aod_als_ceiling,aod_als_dbv,doze_lbm_dbv,doze_hbm_dbv,doze_fallback_active,
 doze_fallback_dbv[2],doze_nolp,lhbm_nits,batch_doze_lbm[2];int batch;bool doze;};
struct mode {struct {int refresh_rate;} timing;};
struct dsi_panel {struct dsi_panel_mi mi; int panel_of_node;struct mode *cur_mode;};
static int fail,calls;
#define of_property_read_bool(n,key) (n)
#define dsi_panel_mi_track_doze_dbv(p) 1
#define dsi_panel_mi_needs_doze_fallback(p) 0
#define dsi_panel_mi_update_cmd_set(p,t,n,v,l) ((void)(v))
#define dsi_panel_mi_queue_dimming(p) ((void)0)
#define dsi_panel_tx_cmd_set(p,t) ((void)(t),calls++,fail)
#define dsi_panel_mi_set_dbv_lp(p,v) ((void)(v),calls++,fail)
#define dsi_panel_mi_aod_write_dbv(p,v) (calls++,fail?fail:((p)->mi.aod_als_dbv=(v)+1,0))
struct dp_soc;
union hal_reo_status {struct {struct {int status;} header;}queue_status;};
struct dp_reo_cmd_info {TAILQ_ENTRY(dp_reo_cmd_info) reo_cmd_list_elem;void (*handler)(struct dp_soc*,int,union hal_reo_status*);int data;};
struct dp_soc {struct {TAILQ_HEAD(cmds,dp_reo_cmd_info) reo_cmd_list;}rx;};
#define HAL_REO_CMD_DRAIN 4
#define qdf_spin_lock_bh(l) assert(!locked++)
#define qdf_spin_unlock_bh(l) assert(!--locked)
#ifndef TAILQ_FOREACH_SAFE
#define TAILQ_FOREACH_SAFE(v,h,f,t) for(v=TAILQ_FIRST(h);v&&((t)=TAILQ_NEXT(v,f),1);v=t)
#endif
static int freed;
#define qdf_mem_free(v) (freed++)
static void callback(struct dp_soc*s,int n,union hal_reo_status*r){assert(!locked&&n==freed&&r->queue_status.header.status==4&&TAILQ_EMPTY(&s->rx.reo_cmd_list));}
'''
c+=fn('src/net/ipv4/tcp_timer.c','u32 tcp_clamp_probe0_to_user_timeout(')
c+=fn('src/kernel/sched/walt/walt_halt.c','static int __ref try_drain_rqs(')
c+=fn(m+'audio-kernel/asoc/codecs/lpass-cdc/lpass-cdc-va-macro.c','static int lpass_cdc_va_macro_core_vote(')
c+=fn(m+'wlan/qca-wifi-host-cmn/dp/wifi3.0/dp_reo.c','void dp_reo_cmdlist_destroy(')
for sig in ['bool dsi_panel_mi_aod_als_supported(','static enum dsi_panel_mi_doze dsi_panel_mi_doze_target(','static int dsi_panel_mi_apply_doze(','int dsi_panel_mi_set_doze(']:
    c+=fn(d,sig)
c+='''
int main(void){
 struct sock sk={{5,90}};
 assert(tcp_clamp_probe0_to_user_timeout(&sk,80)==2);
 sk.i.icsk_user_timeout=60;assert(tcp_clamp_probe0_to_user_timeout(&sk,80)==50);
 try_drain_rqs(&data);assert(drains==2&&sleeps==2&&!locked&&!sleeping);
 struct lpass_cdc_va_macro_priv va={1};
 #define vote(x) lpass_cdc_va_macro_core_vote(&va,x)
 resume_err=1;assert(vote(1)==-EIO&&!count);
 resume_err=0;assert(vote(1)==-ENOTSYNC&&!count);
 votes=1;assert(!vote(1)&&count==1);assert(!vote(0)&&!count);
 struct dp_soc s;struct dp_reo_cmd_info a[5];
 TAILQ_INIT(&s.rx.reo_cmd_list);
 for(int i=0;i<5;i++){a[i].data=i;a[i].handler=callback;TAILQ_INSERT_TAIL(&s.rx.reo_cmd_list,&a[i],reo_cmd_list_elem);}
 dp_reo_cmdlist_destroy(&s);dp_reo_cmdlist_destroy(&s);assert(freed==5&&!locked);
 struct mode mode={{30}};
 struct dsi_panel p={.mi={.doze_active=2,.doze_request=2,.doze=true,.doze_lbm_dbv=10,.doze_hbm_dbv=100,.aod_als_ceiling=5},.panel_of_node=1,.cur_mode=&mode};
 #define apply(x) dsi_panel_mi_set_doze(&p,x)
 fail=-EIO;assert(apply(1)==-EIO&&calls==1);
 p.mi.aod_als_ceiling=0;fail=0;assert(!apply(1)&&calls==2&&!p.mi.aod_als_dbv);
 assert(!apply(1)&&calls==2);
 fail=-EIO;assert(apply(0)==-EIO&&p.mi.doze&&p.mi.doze_request==2);
 fail=0;assert(!apply(0)&&!p.mi.doze&&!p.mi.doze_request&&calls==4);
}
'''
with tempfile.TemporaryDirectory() as t:
    path=Path(t)/'check'
    subprocess.run(['gcc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',path],input=c.encode(),check=True)
    subprocess.run([path],check=True,timeout=10)
print('Marble 100 passed: TCP expiry, WALT repeat, VA vote, REO drain, DSI recovery')
