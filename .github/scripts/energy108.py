"""Apply after all inherited regression checks, before either kernel build."""
from pathlib import Path
import tempfile,subprocess
w=Path('src/kernel/sched/walt/input-boost.c')
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c')
def change(source,old,new):
    if source.count(old)!=1:
        raise ValueError(f'108 source drift: {old}')
    return source.replace(old,new)
def function(source,decl):
    i=source.index('static unsigned int '+decl+'(')
    return source[i:source.index('\n}',i)+2]
w0=w.read_text()
g0=g.read_text()
w1=change(w0,'return min(limit, profile ? 50U : 34U);','''/* At HZ=250 the old 34/50 ms ceilings rounded up to 36/52 ms.
     * Budget whole ticks only for repeats, not the initial contact.
     */
    if (HZ == 250)
        return min(limit, profile ? 48U : 32U);
    return min(limit, profile ? 50U : 34U);'''.replace('    ','\t'))
g1=change(g0,'return id ? 33334 : 25000;','''return id ? 4U * (1000000U / 120U) : 3U * (1000000U / 120U);''')
g1=change(g1,'Release one level after four idle frames at 120 Hz in balanced mode.',
          'Count whole microseconds per idle frame, including truncated samples.')
test="""
#include <assert.h>
#include <stdint.h>
typedef uint64_t u64;
typedef int64_t s64;
#define ARRAY_SIZE(x) (sizeof(x)/sizeof((x)[0]))
#define min(a,b) ((a)<(b)?(a):(b))
"""
for a,b,name in ((w0,w1,'marble_contact_ms'),(g0,g1,'marble_idle_us')):
    test+=function(a,name).replace(name,'old_'+name)+'\n'+function(b,name)+'\n'
test+="""
int main(void){
    const s64 gaps[]={-1,0,1,99999,100000,249999,250000,500000,600000000};
    for(unsigned p=0;p<6;p++){
        for(unsigned limit=0;limit<201;limit++){
            assert(marble_contact_ms(limit,p,0,100000)==limit);
            for(unsigned k=0;k<ARRAY_SIZE(gaps);k++){
                s64 gap=gaps[k],start=10000000;
                unsigned a=old_marble_contact_ms(limit,p,start,start+gap);
                unsigned b=marble_contact_ms(limit,p,start,start+gap);
                assert(b<=a && a<=limit);
                if(HZ!=250 || p>1 || gap<=0 || gap>=250000)assert(a==b);
                else {
                    assert(b==min(limit,p?48U:32U));
                    assert((a+3)/4-(b+3)/4<=1);
                }
            }
        }
        for(unsigned busy=0;busy<=1000;busy++){
            unsigned a=old_marble_idle_us(busy,p),b=marble_idle_us(busy,p);
            if(busy||p>1) assert(a==b);
            else assert(b==(p?4U:3U)*8333U && b<=a && a-b<=2);
        }
    }
}
"""
with tempfile.TemporaryDirectory() as d:
    for hz in (100,250,300,1000):
        subprocess.run(['cc','-x','c','-Wall','-Werror','-O2','-DHZ='+str(hz),'-o',d+'/check','-'],input=test,text=True,check=True)
        subprocess.run([d+'/check'],check=True)
w.write_text(w1)
g.write_text(g1)
print('108: WALT repeat limits and idle Adreno bins passed comparison with 107 at HZ=100/250/300/1000')
