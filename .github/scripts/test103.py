from pathlib import Path
import tempfile,subprocess
def part(path,start):
    s=Path(path).read_text()
    i=s.index(start)
    return s[i:s.index('\n}',i)+2]+'\n'
c="""
#include <stdbool.h>
#include <assert.h>
#include <stdint.h>
typedef uint64_t u64;
typedef int64_t s64;
#define PAGE_SIZE 4096
#define MIN_BUSY 1000
#define FLOOR 5000
#define min(x,y) ((x)<(y)?(x):(y))
"""
c+=part('src/kernel/sched/walt/input-boost.c','static unsigned int marble_contact_ms(')
c+=part('src/drivers/devfreq/governor_msm_adreno_tz.c','static bool marble_quiet_bin(')
c+=part('src/drivers/block/zram/zram_drv.c','static bool page_same_filled(')
s=Path('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c').read_text()
i=s.index('if (temp->active && refresh)')
c+='struct session { bool active; };\nstatic void expire(struct session *temp, bool *refresh){\n'+s[i:s.index('continue;',i)]+'}\n'
c+="""
int main(void){
 unsigned long a[PAGE_SIZE/sizeof(long)],v;
 for(unsigned b=0;b<2;b++){
  for(unsigned i=0;i<sizeof(a)/sizeof(*a);i++) a[i]=b?~0UL:0;
  assert(page_same_filled(a,&v) && v==a[0]);
  for(unsigned i=0;i<sizeof(a)/sizeof(*a);i++){
   a[i]^=1; assert(!page_same_filled(a,&v));a[i]^=1;
  }
 }
 for(unsigned p=0;p<4;p++){
  assert(marble_contact_ms(90,p,0,500)==90);
  assert(marble_contact_ms(90,p,1,250001)==90);
  assert(marble_contact_ms(90,p,1,250000)==(p==0?34:p==1?50:90));
  assert(marble_contact_ms(10,p,1,200000)==10);
  assert(marble_quiet_bin(50000,1,100,p,50000)==(p<=1));
  assert(!marble_quiet_bin(33334,42,100,p,33334));
  assert(!marble_quiet_bin(100000,1000,6000,p,50000));
 }
 struct session t={true};bool update=false;
 expire(&t,&update);assert(update && !t.active);
 update=false;expire(&t,&update);assert(!update);
 t.active=true;expire(&t,0);assert(!t.active);
}
"""
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['cc','-x','c','-Wall','-Werror','-O2','-o',d+'/test','-'],input=c,text=True,check=True)
    subprocess.run([d+'/test'],check=True)
print('103 contact, GPU, ZRAM and VIDC checks passed')
