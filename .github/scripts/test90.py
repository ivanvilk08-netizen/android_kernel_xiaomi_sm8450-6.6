from pathlib import Path
import tempfile, subprocess

def fn(path, name):
    s = Path(path).read_text()
    i = s.index(name + '(')
    return s[s.rfind('\n', 0, i)+1:s.index('\n}', i)+2] + '\n'

a = 'modules/qcom/opensource/audio-kernel/asoc/msm_common.c'
c = r"""
#include <linux/input.h>
#include <stdio.h>
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
#include <string.h>
#include <unistd.h>
typedef uint64_t u64;
typedef unsigned u32;
#define PAGE_SIZE 4096
#define READ_ONCE(v) (v)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*x))
static unsigned marble_profile;
struct kobject {};
struct attribute {};
struct msm_common_pdata { unsigned num_aud_devs, aud_dev_state[3], dsp_sessions_closed; };
static struct msm_common_pdata data = {2, {0,0,42}, 1};
#define to_asoc_mach_common_pdata(k) (&data)
#define DEVICE_ENABLE 1
#define DEVICE_DISABLE 0
#define MAX_USR_INPUT 10
#define pr_err(...)
#define pr_debug(...)
#define pr_err_ratelimited(...) assert(0)
struct cpumask {unsigned bits;};
struct device {int cpu;};
struct dev_pm_qos_request {int active; unsigned latency;};
static struct device devs[8];
static struct dev_pm_qos_request msm_audio_req[8];
static struct cpumask silver_mask = {0x55};
#define topology_core_cpumask(x) (&silver_mask)
#define for_each_possible_cpu(i) for (i=0;i<8;i++)
#define for_each_cpu(i,m) for_each_possible_cpu(i) if ((m)->bits & (1u<<i))
#define get_cpu_device(i) (&devs[i])
#define dev_pm_qos_request_active(r) ((r)->active)
#define DEV_PM_QOS_RESUME_LATENCY 1
#define PM_QOS_CPU_LATENCY_DEFAULT_VALUE 0
#define MSM_LL_QOS_VALUE 300
static int locked, updates, qos_vote_status, qos_client_active_cnt;
#define mutex_lock(l) assert(!locked++)
#define mutex_unlock(l) assert(!--locked)
static int dev_pm_qos_add_request(struct device *d,struct dev_pm_qos_request *r,int t,int v){
 assert(locked && !r->active); if (d==devs) return -1; r->active=1;return 0;
}
static void dev_pm_qos_remove_request(struct dev_pm_qos_request *r){
 assert(locked && r->active);r->active=0;
}
static int dev_pm_qos_update_request(struct dev_pm_qos_request *r,unsigned v){
 assert(locked && r->active);r->latency=v;updates++;return 0;
}
struct snd_kcontrol {};
struct snd_ctl_elem_value {struct {struct {unsigned item[1];} enumerated;} value;};
static struct dev_pm_qos_request latency_pm_qos_req;
"""
c += fn('src/kernel/sched/walt/input-boost.c','marble_input_us')
c += fn('src/drivers/devfreq/governor_msm_adreno_tz.c','marble_idle_us')
c += fn('src/drivers/block/zram/zram_drv.c','page_same_filled')
for name in ['aud_dev_sysfs_store','msm_audio_add_qos_request','msm_audio_remove_qos_request','msm_audio_update_qos_request','msm_qos_ctl_put']:
    c += fn(a,name)
c += r"""
int main(void){
 unsigned intervals[]={200000,150000,100000,125000};
 unsigned idle[]={25000,33334,66667,83334};
 unsigned busy[]={33334,50000,66667,83334};
 for(unsigned i=0;i<4;i++){
  marble_profile=i;
  assert(marble_input_us(EV_ABS,ABS_MT_TRACKING_ID,0)==(i==1?100000:intervals[i]));
  assert(marble_input_us(EV_KEY,BTN_TOUCH,1)==(i==1?100000:intervals[i]));
  assert(marble_input_us(EV_KEY,BTN_TOUCH,2)==intervals[i]);
  assert(marble_input_us(EV_ABS,ABS_MT_POSITION_X,10)==intervals[i]);
  assert(marble_idle_us(0,i)==idle[i] && marble_idle_us(1,i)==busy[i]);
 }
 unsigned long p[PAGE_SIZE/sizeof(long)],v=0;
 for(unsigned b=0;b<2;b++){
  memset(p,b?255:0,sizeof(p)); assert(page_same_filled(p,&v) && v==p[0]);
  for(unsigned i=0;i<ARRAY_SIZE(p);i++){p[i]^=1;assert(!page_same_filled(p,&v));p[i]^=1;}
 }
 assert(aud_dev_sysfs_store(NULL,NULL,"2 1",3)<0 && data.aud_dev_state[2]==42);
 assert(aud_dev_sysfs_store(NULL,NULL,"1",1)<0);
 assert(aud_dev_sysfs_store(NULL,NULL,"1 1",3)==3 && data.aud_dev_state[1]==1);
 msm_audio_add_qos_request();
 assert(msm_audio_req[2].active && msm_audio_req[4].active && !msm_audio_req[6].active);
 struct snd_ctl_elem_value vctl={0};
 vctl.value.enumerated.item[0]=1;
 for(int i=0;i<2;i++) msm_qos_ctl_put(NULL,&vctl);
 assert(updates==2 && msm_audio_req[2].latency==300);
 vctl.value.enumerated.item[0]=0;
 msm_qos_ctl_put(NULL,&vctl); assert(updates==2);
 msm_qos_ctl_put(NULL,&vctl); msm_qos_ctl_put(NULL,&vctl);
 assert(updates==4 && !msm_audio_req[4].latency);
 msm_audio_remove_qos_request();msm_audio_remove_qos_request();
 assert(!locked && !msm_audio_req[2].active && !msm_audio_req[4].active);
}
"""
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['gcc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',d+'/check'],input=c,text=True,check=True)
    subprocess.run([d+'/check'],check=True)
print('Marble 90 passed input/GPU profiles, ZRAM, PCM bounds and sparse audio QoS transitions')
