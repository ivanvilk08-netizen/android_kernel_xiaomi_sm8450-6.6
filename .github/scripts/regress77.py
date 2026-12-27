from pathlib import Path
import tempfile,subprocess
def fn(s,sig):
 a=s.index(sig)
 return s[a:s.index('\n}',a)+2]
w=Path('src/kernel/sched/walt/input-boost.c').read_text()
z=Path('src/drivers/block/zram/zram_drv.c').read_text()
body=r"""
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
#include <errno.h>
typedef int64_t ktime_t,s64;
typedef uint64_t u64;
struct work_struct {int x;};
struct cpufreq_policy {int cpu, related_cpus, constraints;} pol[8];
struct cpu_sync {unsigned cpu,input_boost_min;} sync_info[8];
struct freq_qos_request {int min,allocated;} qos_req[8];
static int refs,requests,failat,delay,input_boost_wq;
static bool sched_boost_active;
static int64_t last_input_time,now;
static unsigned sysctl_input_boost_ms=40,sysctl_sched_boost_on_input=1,sysctl_input_boost_freq[8];
#define per_cpu(v,i) v[i]
#define cpumask_first(m) __builtin_ctz(m)
#define pr_debug(...) ((void)0)
#define pr_err(...) ((void)0)
#define pr_err_ratelimited(...) assert(0)
#define freq_qos_request_active(r) ((r)->allocated)
#define FREQ_QOS_MIN_DEFAULT_VALUE 0
#define for_each_possible_cpu(i) for(i=0;i<8;i++)
#define READ_ONCE(v) (v)
#define alloc_workqueue(a,b,c) 1
#define INIT_WORK(a,b) ((void)0)
#define INIT_DELAYED_WORK(a,b) ((void)0)
#define cpufreq_cpu_get(i) (refs++,&pol[i])
#define cpufreq_cpu_put(p) (--refs)
#define freq_qos_add_request(c,r,f,v) ((r)==qos_req+failat?-1:(requests++,(r)->allocated=1,0))
#define freq_qos_remove_request(r) (requests--,(r)->allocated=0)
#define input_register_handler(h) 0
#define destroy_workqueue(q) ((void)0)
#define atomic64_read(n) (*(n))
#define ktime_to_us(x) (x)
#define ktime_get() now
#define cancel_delayed_work_sync(w) (delay=0)
#define queue_delayed_work(q,w,d) (delay=(d))
#define msecs_to_jiffies(d) (d)
static int sched_set_boost(int i){return 0;}
static int freq_qos_update_request(struct freq_qos_request*r,int v){assert(r->allocated);r->min=v;return 0;}
"""
body+='\n'.join(fn(w,t) for t in ['int input_boost_init(', 'static void boost_adjust_notify(', 'static void do_input_boost_rem(', 'static unsigned int marble_budget_ms('])
body+="""
static void update_policy_online(void){
 boost_adjust_notify(&pol[3]);boost_adjust_notify(&pol[6]);boost_adjust_notify(&pol[7]);
}
"""
body+=fn(w,'static void do_input_boost(')
body+=r"""
struct slot {int ac_time,flags;};
struct zram {unsigned long disksize;struct slot*table;};
static int locked,checks;
#define PAGE_SHIFT 12
#define ZRAM_WB 1
#define ZRAM_UNDER_WB 2
#define ZRAM_SAME 4
#define ZRAM_IDLE 8
#define CONFIG_ZRAM_TRACK_ENTRY_ACTIME 1
#define ktime_after(a,b) ((a)>(b))
#define zram_allocated(z,i) ((i)%5)
#define zram_slot_lock(z,i) assert(!locked++)
#define zram_slot_unlock(z,i) assert(locked--==1)
#define cond_resched() do{assert(!locked);checks++;}while(0)
#define zram_test_flag(z,i,f) ((z)->table[i].flags&(f))
#define zram_set_flag(z,i,f) ((z)->table[i].flags|=(f))
#define zram_clear_flag(z,i,f) ((z)->table[i].flags&=~(f))
#include <stdlib.h>
"""
body+=fn(z,'static void mark_idle(')
body+=r"""
int main(void){
 for(int i=0;i<8;i++){
  pol[i].cpu=i;pol[i].related_cpus=i<4?15:i<7?112:128;
  sysctl_input_boost_freq[i]=i+100;
 }
 int failures[]={0,4,7};
 for(int i=0;i<3;i++){
  failat=failures[i];assert(input_boost_init()<0&&!refs&&!requests);
 }
 failat=8;
 assert(!input_boost_init()&&!refs&&requests==3);
 last_input_time=1000000;now=1015000;
 do_input_boost(NULL);
 assert(qos_req[0].min==103&&qos_req[4].min==106&&qos_req[7].min==107);
 assert(delay==25&&sched_boost_active);
 delay=0;do_input_boost_rem(NULL);
 now=1040000;do_input_boost(NULL);
 assert(!delay&&!sched_boost_active);
 for(int j=0;j<8;j++)assert(!qos_req[j].min);
 puts("WALT 4+3+1 policy registration, unwind, late boost and release passed");
 for(unsigned long gb=8;gb<=16;gb+=4){
  unsigned long n=gb<<18;
  struct zram z={n<<12,calloc(n,sizeof(struct slot))};
  assert(z.table);
  for(unsigned long i=0;i<n;i++)z.table[i]=(struct slot){i%2,(i/2)%8};
  checks=0;mark_idle(&z,1);
  assert(!locked&&checks==n/256);
  for(unsigned long i=0;i<n;i++)
   assert(!!(z.table[i].flags&8)==!!((i%5)&&!((i/2)%8)&&!(i%2)));
  printf("%lu GiB logical ZRAM scan: %lu slots, %d scheduling checks outside locks\n",gb,n,checks);
  free(z.table);
 }
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'regress'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-o',exe,'-'],input=body,text=True,check=True)
 subprocess.run([exe],check=True)
