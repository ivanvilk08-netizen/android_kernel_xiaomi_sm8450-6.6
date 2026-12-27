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
gc=src('src/fs/f2fs/gc.c')
assert 'pwrscale->time = end;' in k and 'ktime_us_delta(end, pwrscale->time)' in k
assert k.count('spin_lock(&marble_sample_lock)')==k.count('spin_unlock(&marble_sample_lock)')==3
assert gc.count('wake_up_all(fggc_wq);')==3
assert t.count('atomic_cmpxchg(&core_data->suspended,')==2
assert 'cpu != cpumask_first(policy->related_cpus)' in w
assert z.count('if (!(index & 255))')>=2
body=r"""
#include <stdint.h>
#include <limits.h>
#include <stdbool.h>
#include <assert.h>
#include <stdio.h>
typedef unsigned int u32;
typedef uint64_t u64;
typedef int64_t s64,ktime_t;
#define NSEC_PER_SEC 1000000000L
#define USEC_PER_SEC 1000000L
#define DIV_ROUND_UP(x,y) (((x)+(y)-1)/(y))
#define FLOOR 5000
#define MIN_BUSY 1000
struct state { bool runtime_pm_prevented; };
static int held;
#define wlan_hdd_is_cpu_cxpc_allowed(ctx,v) ((v)>=100)
#define hif_pm_runtime_get_noresume(a,b) (++held)
#define hif_pm_runtime_put(a,b) (--held)
static void vote(struct state *hdd_ctx, bool is_any_sta_connected,unsigned long curr_val){
"""
a=wifi.index('	if (!hdd_ctx->runtime_pm_prevented &&')
body+=wifi[a:wifi.index('	qdf_spin_unlock_irqrestore(',a)]+'}\n'
body+='\n'.join([fn(w,'static unsigned int marble_budget_ms('),fn(g,'static bool marble_quiet_bin('),fn(z,'static ktime_t marble_idle_cutoff('),fn(d,'static u32 marble_gamma_wait_us(')])
body+=r"""
int main(void) {
 struct state s={0};
 vote(&s,true,1);vote(&s,true,5);assert(held==1);
 vote(&s,false,5);vote(&s,false,5);assert(held==0);
 vote(&s,true,1);vote(&s,true,100);assert(!held);
 for(int ms=0;ms<=150;ms++){
  unsigned value=marble_budget_ms(40,1000000,1000000+1000*ms);
  assert(value==(ms>=40?0:40-ms));
 }
 assert(!marble_budget_ms(0,1000000,1000100));
 assert(!marble_budget_ms(100000,1000,INT64_MAX));
 for(int i=0;i<4;i++){
  assert(marble_quiet_bin(100000,999,3000,i,50000)==(i<=1));
  assert(!marble_quiet_bin(100000,1000,3000,i,50000));
  assert(!marble_quiet_bin(50000,500,7000,i,50000));
  assert(marble_quiet_bin(50000,499,7000,i,50000));
  assert(!marble_quiet_bin(90000,450,3000,i,50000));
 }
 assert(marble_idle_cutoff(10000000000LL,9)==1000000000LL);
 assert(marble_idle_cutoff(10000000000LL,10)<0);
 assert(marble_idle_cutoff(10000000000LL,UINT64_MAX)<0);
 unsigned fps[]={30,60,90,120};
 for(int i=0;i<4;i++){
  unsigned period=DIV_ROUND_UP(USEC_PER_SEC,fps[i]);
  for(unsigned j=0;j<=period+1;j++)
   assert(marble_gamma_wait_us(fps[i],j)==(j>=period?0:period-j));
 }
 assert(!marble_gamma_wait_us(0,1));
 puts("WALT delay, GPU quiet bins, ZRAM cutoff, Wi-Fi votes and 30/60/90/120 Hz gamma timing passed");
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'tests'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-o',exe,'-'],input=body,text=True,check=True)
 subprocess.run([exe],check=True)
