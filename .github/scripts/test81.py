from pathlib import Path
import tempfile,subprocess,sys
def fn(s,sig):
 a=s.index(sig)
 return s[a:s.index('\n}',a)+2]+'\n'
root=Path('src/drivers')
u=(root/'usb/typec/ucsi/ucsi.c').read_text()
q=(root/'ufs/host/ufs-qcom.c').read_text()
c=(root/'cpufreq/qcom-cpufreq-hw.c').read_text()
base='baseline' in sys.argv
body=r"""
#include <stdint.h>
#include <limits.h>
#include <errno.h>
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
typedef uint8_t u8;
typedef uint16_t u16;
typedef uint32_t u32;
typedef uint64_t u64;
typedef int32_t s32;
#define UCSI_CONSTAT_CONNECTED 8
#define UCSI_CONSTAT_PARTNER_FLAGS(x) (((x)>>5)&255)
#define UCSI_CONSTAT_PARTNER_FLAG_USB 1
#define UCSI_CONSTAT_PARTNER_TYPE(x) ((x)>>13)
#define UCSI_CONSTAT_PARTNER_TYPE_UFP 2
#define UCSI_CONSTAT_PARTNER_TYPE_DFP 1
#define UCSI_CONSTAT_PARTNER_TYPE_CABLE_AND_UFP 4
#define UCSI_CONSTAT_PARTNER_TYPE_CABLE 3
#define UCSI_CONSTAT_PARTNER_TYPE_DEBUG 5
#define UCSI_CONSTAT_PARTNER_TYPE_AUDIO 6
#define fallthrough ((void)0)
enum usb_role {USB_ROLE_NONE, USB_ROLE_HOST, USB_ROLE_DEVICE};
struct ucsi_connector {struct {u16 flags;} status;};
static int role,events;
#define typec_set_mode(...)
#define typec_set_data_role(...)
#define usb_role_switch_set_role(s,r) (events++,role=(r),0)
#define dev_err(...)
#define dev_dbg(...)
#define UCSI_GET_CONNECTOR_STATUS 1
#define UCSI_CONNECTOR_NUMBER(x) 1
static u16 incoming;
#define ucsi_send_command(u,c,p,l) ((p)->flags=incoming,1)
#define ucsi_register_partner(...)
#define ucsi_pwr_opmode_change(...)
#define ucsi_port_psy_changed(...)
#define ucsi_unregister_partner(...)
#define S32_MAX INT_MAX
#define U32_MAX UINT_MAX
#define WRITE_ONCE(a,b) (a=b)
#define READ_ONCE(a) (a)
#define for_each_cpu(i,m) for((i)=0;(i)<*(m);++(i))
enum constraint {QOS_PERF,QOS_POWER,QOS_MAX};
struct dev_pm_qos_request {int val;};
struct qos_cpu_group {int mask;unsigned votes[2],curr_vote;bool voted;struct dev_pm_qos_request *qos_req;};
static int fail=-1,idx;
static int dev_pm_qos_update_request(struct dev_pm_qos_request *r,int v){
 if(idx++==fail)return -EIO;
 r->val=v;return 0;
}
struct freq_qos_request {int value;};
struct freq_qos_request qos_min_req[8];
#define per_cpu(v,i) v[i]
#define cpus_read_lock()
#define cpus_read_unlock()
#define cpu_online(i) 0
#define freq_qos_request_active(r) true
#define freq_qos_update_request(r,v) ((r)->value=v,0)
struct cpufreq_counter {u32 prev_cycle_counter;u64 total_cycle_counter;};
static u64 ticks(struct cpufreq_counter *cpu_counter,u32 val){
 u64 cycle_counter_ret;
"""
a=c.index('	val = readl_relaxed(data->base + soc_data->reg_cycle_cntr')
body+=c[c.index('\n',a):c.index('	spin_unlock_irqrestore',a)]+'return cycle_counter_ret;}\n'
body+=fn(u,'static void ucsi_partner_change(')+fn(u,'static int ucsi_check_connection(')
body+=fn(q[q.rindex('static int ufs_qcom_update_qos_constraints('):],'static int ufs_qcom_update_qos_constraints(')
body+=fn(q[q.rindex('static int ufs_qcom_mod_min_cpufreq('):],'static int ufs_qcom_mod_min_cpufreq(')
body+=r"""
int main(void){
 struct cpufreq_counter ctr={UINT_MAX,0};
 assert(ticks(&ctr,0)==(BASE?0:1));
 struct ucsi_connector con={0};
 incoming=8|32|(2<<13);
 ucsi_check_connection(&con);assert(role==USB_ROLE_HOST);
 for(int i=0;i<100;i++) ucsi_check_connection(&con);
 int repeated=events-1;
 assert(repeated==(BASE?100:0));
 incoming=32|(2<<13);
 ucsi_check_connection(&con);assert(role==(BASE?USB_ROLE_HOST:USB_ROLE_NONE));
 incoming=8|32|(1<<13);
 ucsi_check_connection(&con);assert(role==USB_ROLE_DEVICE);
 incoming=8|(3<<13);
 ucsi_check_connection(&con);assert(role==USB_ROLE_NONE);
 incoming=8|32|(4<<13);
 ucsi_check_connection(&con);assert(role==USB_ROLE_HOST);
 struct dev_pm_qos_request slots[4];
 for(fail=0;fail<4;fail++){
  for(int j=0;j<4;j++)slots[j].val=INT_MAX;
  struct qos_cpu_group g={4,{10,0},INT_MAX,false,slots};
  idx=0;assert(ufs_qcom_update_qos_constraints(&g,QOS_PERF)==-EIO);
  if(g.voted)assert(!ufs_qcom_update_qos_constraints(&g,QOS_MAX));
  for(int j=0;j<4;j++)assert(slots[j].val==(BASE&&j<fail?10:INT_MAX));
 }
 qos_min_req[4].value=2100000;
 assert(!ufs_qcom_mod_min_cpufreq(4,300000));
 assert(qos_min_req[4].value==(BASE?2100000:300000));
 printf("Marble %d: duplicate USB role requests %d, offline policy minimum %d, wrap delta %llu\n",BASE?80:81,repeated,qos_min_req[4].value,(unsigned long long)ctr.total_cycle_counter);
}
"""
if not base:
 assert 'atomic_xchg(&host->num_reqs_threshold, 0)' in q
 assert 'qcg->curr_vote = S32_MAX;' in q
 assert 'ucsi->connector = NULL;' in fn(u,'void ucsi_unregister(')
 assert 'ucsi_partner_task(con, ucsi_check_connection, 1, HZ)' in fn(u,'static int ucsi_init(')
with tempfile.TemporaryDirectory() as tmp:
 subprocess.run(['cc','-std=gnu11','-DBASE='+str(int(base)),'-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',tmp+'/test'],input=body,text=True,check=True)
 subprocess.run([tmp+'/test'],check=True)
