from pathlib import Path
import tempfile,subprocess
def func(s,start):
 a=s.index(start)
 return s[a:s.index('\n}',a)+2]
c=Path("modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_core.c").read_text()
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c').read_text()
assert 'xchg(&ts_esd->irq_status, false)' in c and 'WRITE_ONCE(ts_esd->irq_status, true)' in c
assert 'sample = devfreq->last_status;' in g
body="""
#include <assert.h>
#include <limits.h>
#include <stdint.h>
typedef uint64_t u64;
typedef int64_t s64;
#define min(a,b) ((a)<(b)?(a):(b))
#define clamp_t(t,x,a,b) ((t)(x)<(t)(a)?(t)(a):min((t)(x),(t)(b)))
""" + func(c,'static unsigned int goodix_axis76(')+'\n'+func(g,'static int marble_next_level(')+"""
int main(void){
 assert(goodix_axis76(540,0,1080)==540);
 assert(goodix_axis76(65535,0,1080)==1080);
 assert(goodix_axis76(540,1080,1080)==540);
 assert(goodix_axis76(720,1440,1080)==540);
 assert(goodix_axis76(2400,4800,2400)==1200);
 assert(goodix_axis76(1200,2400,0)==0);
 for(unsigned i=0;i<65536;i++){
  assert(goodix_axis76(i,2160,1080)==min(i/2,1080u));
  assert(goodix_axis76(i,3200,2400)==min(i*3/4,2400u));
 }
 for(int n=1;n<32;n++) for(int l=0;l<n;l++){
  assert(marble_next_level(l,INT_MIN,n)==l);
  assert(marble_next_level(l,INT_MAX,n)==l);
  for(int d=1-n;d<n;d++)
    assert(marble_next_level(l,d,n)==(l+d<0?0:min(l+d,n-1)));
 }
}
"""
with tempfile.TemporaryDirectory() as d:
 p=Path(d)/'check'
 subprocess.run(['gcc','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-o',p,'-'],input=body,text=True,check=True)
 subprocess.run([p],check=True)
print('GT9916S axis boundaries and Adreno level deltas passed')
