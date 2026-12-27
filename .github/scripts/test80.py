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
import sys
v=src(m+'video-driver/driver/vidc/src/msm_vidc_power.c')
baseline=len(sys.argv)>1 and sys.argv[1]=='baseline'
body=r"""
#include <stdint.h>
#include <stdbool.h>
#include <stdio.h>
#include <assert.h>
#include <limits.h>
#include <errno.h>
typedef uint32_t u32;
typedef uint64_t u64;
struct msm_vidc_core {int lock;};
struct msm_vidc_buffer {u32 data_size;};
struct msm_vidc_inst {
 struct msm_vidc_core *core;
 struct {struct {struct msm_vidc_buffer *list;} input;} buffers;
 struct {int power_mode;u32 buffer_counter,nom_threshold;} power;
 u32 max_input_data_size;
 bool active,image;
};
#define VIDC_POWER_TURBO 1
#define DCVS_WINDOW 6
#define is_image_session(i) ((i)->image)
#define mutex_lock(p) assert(!(*(p))++)
#define mutex_unlock(p) assert(--(*(p))==0)
#define d_vpr_e(...)
#define i_vpr_e(...)
#define i_vpr_hp(...)
#define trace_msm_vidc_perf_power_scale(...)
#define max(a,b) ((a)>(b)?(a):(b))
#define list_for_each_entry(x,h,m) for(x=*(h);x;x=NULL)
#define msm_vidc_scale_clocks(i) 0
static int votes,fail;
static int msm_vidc_scale_buses(struct msm_vidc_inst *inst) {
 votes++;
 inst->power.power_mode=inst->image||inst->power.buffer_counter<3;
 return fail?-EIO:0;
}
struct page {int x;};struct bio {int x;};
struct zram {int wb,err;unsigned long entry;};
static int held,locks,accesses,panics;
#define zram_slot_lock(z,i) do{assert(!held++);locks++;}while(0)
#define zram_slot_unlock(z,i) assert(!--held)
#define zram_test_flag(z,i,f) ((z)->wb)
#define zram_get_element(z,i) ((z)->entry)
#define zram_accessed(z,i) do{assert(held);accesses++;}while(0)
#define zram_read_from_zspool(z,p,i) ((z)->err)
#define read_from_bdev(z,p,b,parent) ((z)->err)
#define WARN_ON(x) (x)
#define panic(...) panics++
struct devfreq_dev_status {unsigned long busy_time,total_time,current_frequency;};
struct profile {unsigned long freq_table[1];};
struct devfreq {struct profile *profile;};
struct devfreq_msm_adreno_tz_data {int x;};
static unsigned long acc_total,acc_relative_busy,divs,locked_divs;
#define spin_lock(x) assert(!held++)
#define spin_unlock(x) assert(!--held)
#define do_div(x,y) do{divs++;locked_divs+=held;x/=(y);}while(0)
"""
if not baseline:
 for name in ('int marble_decode_bps','int marble_encode_bps','bool marble_video_turbo'):
  body+=fn(v,'static '+name+'(')+'\n'
 assert 'inst->power.dcvs_flags = 0;' in fn(v,'static int msm_vidc_apply_dcvs(').split('power = &inst')[0]
 assert 'zram_accessed(zram, index)' in fn(z,'static int zram_write_page(')
 for op in ('write','read'):assert 'zram_slot_lock' not in fn(z,'static void zram_bio_'+op+'(')
 assert 'zram_accessed' in fn(z,'static int zram_bvec_read_partial(')
body+=fn(v,'int msm_vidc_scale_power(')+'\n'
body+=fn(z[z.rindex('static int zram_read_page('):],'static int zram_read_page(')+'\n'
body+=fn(g,'void compute_work_load(')+'\n'
body+=r"""
int main(void){
 struct msm_vidc_core c={0};
 struct msm_vidc_buffer b={4096};
 struct msm_vidc_inst i={.core=&c,.buffers.input.list=&b,.power.nom_threshold=3};
 msm_vidc_scale_power(&i,false);
 assert(votes==1&&i.power.power_mode);
 i.power.buffer_counter=3;
 msm_vidc_scale_power(&i,false);
 int stale=i.power.power_mode;
 fail=1;msm_vidc_scale_power(&i,true);fail=0;
 int old=votes;
 b.data_size=0;msm_vidc_scale_power(&i,false);assert(votes==old);
 b.data_size=128;msm_vidc_scale_power(&i,false);
 int retried=votes-old;
 assert(!c.lock);
 struct zram ram={0};struct bio parent={0};
 assert(!zram_read_page(&ram,NULL,0,&parent));
 #if BASE
 zram_slot_lock(&ram,0);zram_accessed(&ram,0);zram_slot_unlock(&ram,0);
 #endif
 assert(accesses==1&&!held);
 int nr=locks;
 assert(!zram_read_page(&ram,NULL,0,NULL)&&accesses==1);
 ram.wb=1;ram.err=-EIO;assert(zram_read_page(&ram,NULL,0,NULL)==-EIO);
 assert(!held&&accesses==1);
 struct profile p={{800000000}};struct devfreq d={&p};
 unsigned long sum=0;
 for(unsigned n=0;n<3000;n++){
  struct devfreq_dev_status s={n%3?1200:0,8333,n%3==2?400000000:800000000};
  compute_work_load(&s,NULL,&d);
  sum+=s.busy_time*s.current_frequency/p.freq_table[0];
 }
 assert(acc_total==3000*8333&&acc_relative_busy==sum&&!held);
 printf("stale turbo %d, retry %d, RAM read locks %d, backing panic %d, GPU divisions %lu, locked %lu\n",stale,retried,nr,panics,divs,locked_divs);
 #if BASE
 assert(stale&&!retried&&nr==2&&panics==1&&divs==3000&&locked_divs==3000);
 #else
 assert(!stale&&retried==1&&nr==1&&!panics&&divs==1000&&!locked_divs);
 i.image=true;msm_vidc_scale_power(&i,false);assert(i.power.power_mode);
 assert(marble_decode_bps(100000,120)==96000000);
 assert(marble_decode_bps(4194304,120)==INT_MAX);
 assert(marble_decode_bps(UINT_MAX,UINT_MAX)==INT_MAX);
 assert(marble_encode_bps(1000001,120,30)==4000004);
 assert(marble_encode_bps(INT_MAX,120,30)==INT_MAX);
 assert(marble_encode_bps(555,60,0)==555);
 #endif
}
"""
with tempfile.TemporaryDirectory() as tmp:
 subprocess.run(['cc','-std=gnu11','-DBASE='+str(int(baseline)),'-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-','-o',tmp+'/test'],input=body,text=True,check=True)
 subprocess.run([tmp+'/test'],check=True)
