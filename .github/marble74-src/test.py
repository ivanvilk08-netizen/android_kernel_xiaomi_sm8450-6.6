from pathlib import Path
import tempfile,subprocess
def fn(src,sig):
 a=src.index(sig)
 return src[a:src.index('\n}',a)+2]
w=Path('src/kernel/sched/walt/input-boost.c').read_text()
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c').read_text()
z=Path('src/drivers/block/zram/zram_drv.c').read_text()
assert z.count('submit_bio_wait(&bio);')==2
for t in z.split('submit_bio_wait(&bio);')[1:]:assert t.lstrip().startswith('bio_uninit(&bio);')
body=r"""
#include <assert.h>
#include <stdbool.h>
#include <stdio.h>
#include <stdint.h>
#include <linux/input.h>
typedef uint64_t u64;
typedef int64_t s64;
#define READ_ONCE(v) (v)
#define test_bit(bit,field) ((field)&(1ULL<<(bit)))
#define FLOOR 5000
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(*x))
struct input_dev {u64 propbit,absbit;};
struct input_handle {struct input_dev *dev;};
static unsigned marble_profile,sysctl_input_boost_ms=40,sysctl_input_boost_freq[8]={100};
static s64 clock_us,last_input_time;
static unsigned boosts;
#define for_each_possible_cpu(i) for(i=0;i<8;i++)
#define atomic64_read(p) (*(p))
#define ktime_get() clock_us
#define ktime_to_us(v) v
#define work_pending(p) 0
#define atomic64_cmpxchg(p,a,b) __sync_val_compare_and_swap(p,a,b)
#define queue_work(w,p) (++boosts)
"""
body+='\n'.join([fn(w,'static unsigned int marble_input_us('),fn(w,'static bool marble_repeat_touch('),fn(w,'static void inputboost_input_event('),fn(g,'static bool marble_light_window(')])
body+=r"""
int main(void){
 struct input_dev dev={1ULL<<INPUT_PROP_DIRECT,1ULL<<ABS_MT_TRACKING_ID};
 struct input_handle h={&dev};
 for(int profile=0;profile<4;profile++){
  marble_profile=profile;
  boosts=last_input_time=0;
  clock_us=1000000;
  inputboost_input_event(&h,EV_ABS,ABS_MT_TRACKING_ID,1);
  assert(boosts==1);
  for(int i=1;i<=120;i++){
   clock_us+=8333;
   inputboost_input_event(&h,EV_ABS,ABS_MT_POSITION_Y,i);
   inputboost_input_event(&h,EV_ABS,ABS_MT_TOUCH_MAJOR,i);
   inputboost_input_event(&h,EV_SYN,SYN_REPORT,0);
  }
  printf("Profile %d, one second swipe at 120 Hz, WALT requests %u\n",profile,boosts);
  assert(profile<2?boosts==1:boosts>1);
  int prev=boosts;
  clock_us+=300000;
  inputboost_input_event(&h,EV_ABS,ABS_MT_TRACKING_ID,-1);
  assert(boosts==prev);
  inputboost_input_event(&h,EV_ABS,ABS_MT_TRACKING_ID,2);
  assert(boosts==prev+1);
 }
 marble_profile=1;boosts=0;clock_us+=500000;
 inputboost_input_event(&h,EV_KEY,KEY_VOLUMEUP,1);assert(boosts==1);
 dev.propbit=0;clock_us+=500000;
 inputboost_input_event(&h,EV_ABS,ABS_X,4);assert(boosts==2);
 sysctl_input_boost_ms=0;clock_us+=500000;
 inputboost_input_event(&h,EV_KEY,KEY_POWER,1);assert(boosts==2);
 for(int p=0;p<4;p++){
  assert(marble_light_window(50000,2000,10000,400,p)==(p<2));
  assert(!marble_light_window(50000,2001,10000,400,p));
  assert(!marble_light_window(50000,2000,10000,401,p));
  assert(!marble_light_window(30000,1100,10000,300,p));
  assert(!marble_light_window(50000,1500,1000,0,p));
 }
 puts("Contact, release, input disabled, key, non-direct device, GPU load boundaries and ZRAM lifecycle checks passed");
}
"""
with tempfile.TemporaryDirectory() as td:
 path=td+'/test'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-x','c','-o',path,'-'],input=body,text=True,check=True)
 subprocess.run([path],check=True)
