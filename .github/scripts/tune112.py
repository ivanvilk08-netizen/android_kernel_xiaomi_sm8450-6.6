"""Marble 112 Nova candidate. Apply after the pinned 111 overlay."""
from pathlib import Path
import tempfile,subprocess,re

w=Path('src/kernel/sched/walt/input-boost.c')
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c')
def edit(s,a,b):
    if s.count(a)!=1:raise RuntimeError('112 source drift: '+a)
    return s.replace(a,b)
ws=w.read_text()
gs=g.read_text()
ws=edit(ws,'after 100 ms in balanced mode.', 'after 100 ms in balanced and gaming modes.')
ws=edit(ws,'if (id == 1 && ((type == EV_ABS && code == ABS_MT_TRACKING_ID &&',
        'if ((id == 1 || id == 3) && ((type == EV_ABS && code == ABS_MT_TRACKING_ID &&')
ws=edit(ws,'stamp - previous >= 250000 || profile > 1)\n\t\treturn limit;',
'''stamp - previous >= 250000)
		return limit;
	/* Leave the first contact alone. Keep a gap between repeated
	 * gaming QoS floors even with a long vendor boost duration.
	 * WALT may still raise frequency when the workload needs it.
	 */
	if (profile == 3)
		return min(limit, 64U);
	if (profile > 1)
		return limit;''')
# A delayed sample with 51 ms of work in 300 ms is not a continuous burst.
# Leave sustained work and a busy most recent interval on the fast path.
helper='''static bool marble_dense_burst(u64 total, u64 busy, u64 recent, u64 work)
{
	if (busy <= CEILING || !recent || !work)
		return false;

	/* Compare against half without multiplying a potentially long bin. */
	return busy >= total - total / 2 || work >= recent - recent / 2;
}

'''
i=gs.index('static bool marble_light_window(')
i=gs.rfind('\n}',0,i)+2
gs=gs[:i]+'\n\n'+helper.rstrip()+gs[i:]
gs=edit(gs,'priv->bin.busy_time > CEILING) {',
'''marble_dense_burst(priv->bin.total_time, priv->bin.busy_time,
					   stats->total_time, stats->busy_time)) {''')
def body(s,decl):
    i=s.index(decl)
    return s[i:s.index('\n}',i)+2]+'\n'
c='''
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
#include <linux/input-event-codes.h>
typedef uint64_t u64;
typedef int64_t s64;
#define READ_ONCE(v) (v)
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define min(a,b) ((a)<(b)?(a):(b))
static unsigned int marble_profile;
'''
c+=re.search(r'(?m)^#define CEILING\s+[0-9]+',gs)[0]+'\n'
c+=body(gs,'static bool marble_dense_burst(')
for name in ['marble_input_us','marble_contact_ms']:
    decl='static unsigned int '+name+'('
    c+=body(w.read_text(),decl).replace(name,'before_'+name)+body(ws,decl)
c+='''
int main(void) {
 assert(!marble_dense_burst(300000,51000,300000,51000));
 assert(marble_dense_burst(60000,51000,60000,51000));
 assert(marble_dense_burst(300000,51000,8000,4000));
 assert(!marble_dense_burst(60000,51000,8000,0));
 assert(!marble_dense_burst(50000,50000,50000,50000));
 for (u64 t=50001;t<400000;t+=137)
  for(u64 b=0;b<=t;b+=1001)
   assert(marble_dense_burst(t,b,t,b)==(b>CEILING && b*2>=t));
 for(unsigned p=0;p<6;p++){
  marble_profile=p;
  assert(marble_input_us(EV_ABS,ABS_MT_POSITION_X,10)==before_marble_input_us(EV_ABS,ABS_MT_POSITION_X,10));
  assert(marble_input_us(EV_ABS,ABS_MT_TRACKING_ID,-1)==before_marble_input_us(EV_ABS,ABS_MT_TRACKING_ID,-1));
  assert(marble_input_us(EV_KEY,BTN_TOUCH,1)==(p==3?100000:before_marble_input_us(EV_KEY,BTN_TOUCH,1)));
  for(unsigned ms=0;ms<500;ms++){
   assert(marble_contact_ms(ms,p,0,50000)==ms);
   assert(marble_contact_ms(ms,p,100,250100)==ms);
   unsigned a=marble_contact_ms(ms,p,100,100100);
   unsigned b=before_marble_contact_ms(ms,p,100,100100);
   assert(a<=b && a==(p==3?min(64U,ms):b));
  }
 }
}
'''
with tempfile.TemporaryDirectory() as d:
    for hz in (100,250,300,1000):
        subprocess.run(['cc','-DHZ='+str(hz),'-O2','-Wall','-Werror','-xc','-','-o',d+'/test'],input=c,text=True,check=True)
        subprocess.run([d+'/test'],check=True)
w.write_text(ws)
g.write_text(gs)
print('112: WALT contact interval and Adreno burst tests passed at four HZ values')
