"""Apply on top of Marble 112. Abort before compiling on source drift."""
from pathlib import Path
import tempfile,subprocess,re
def sub(s,old,new):
    if s.count(old)!=1:raise RuntimeError(('113 source drift',old,s.count(old)))
    return s.replace(old,new)
w=Path('src/kernel/sched/walt/input-boost.c')
g=Path('src/drivers/devfreq/governor_msm_adreno_tz.c')
v=Path('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c')
u=Path('src/drivers/ufs/host/ufs-qcom.c')
z=Path('src/drivers/block/zram/zram_drv.c')
ws=sub(w.read_text(),'return min(limit, 64U);','return min(limit, 56U);')
ws=sub(ws,'return min(limit, profile ? 48U : 32U);','return min(limit, profile ? 40U : 32U);')
ws=sub(ws,'return min(limit, profile ? 50U : 34U);','return min(limit, profile ? 40U : 34U);')
# Avoid consuming a new budget twice when an event requeues a running worker.
ws=sub(ws,'\tduration = marble_contact_ms(duration,','''\tif (stamp == previous)
\t\treturn;
\tduration = marble_contact_ms(duration,''')
# Ignore mirrored legacy pressure on direct MT panels. No filtering of input packets.
ws=sub(ws,'code != ABS_MT_TOUCH_MINOR && code != ABS_MT_PRESSURE)',
       'code != ABS_MT_TOUCH_MINOR && code != ABS_MT_PRESSURE &&\n\t    code != ABS_PRESSURE)')
gs=sub(g.read_text(),'if (!busy && id <= 1)','''/* Six 120 Hz intervals of zero work in gaming. Never age a busy
\t * frame through this shorter path.
\t */
\tif (!busy && id == 3)
\t\treturn 6U * (1000000U / 120U);
\tif (!busy && id <= 1)''')
gs=sub(gs,'if (recent >= FLOOR)\n\t\treturn true;\n\tif (profile > 1)',
'''if (recent >= FLOOR)
\t\treturn true;
\t/* A series of short idle samples can outlive the last job.
\t * Allow two full windows in gaming, even for very small tails.
\t */
\tif (profile == 3)
\t\treturn total >= 2ULL * idle;
\tif (profile > 1)''')
gs=sub(gs,'busy * 100 <= total * 4 &&','busy * 25 <= total &&')
gs=sub(gs,'work * 100 <= recent * 4;','work * 25 <= recent;')
# Expiry of an empty decoder must cause a bus refresh when another session
# only recalculates clocks. Do not retain its clock vote during a short gap.
vs=sub(v.read_text(),'''\t\tif (!temp->max_input_data_size)
\t\t\tcontinue;

\t\t/* Release an expired session''','''\t\tif (!temp->max_input_data_size) {
\t\t\t/* A bus vote may outlive the last input buffer. Only
\t\t\t * retire it when the caller can refresh the bus too.
\t\t\t */
\t\t\tif (refresh && temp->active && is_decode_session(temp) &&
\t\t\t    !is_active_session(temp->last_qbuf_time_ns, curr_time_ns)) {
\t\t\t\ttemp->active = false;
\t\t\t\t*refresh = true;
\t\t\t}
\t\t\tcontinue;
\t\t}

\t\t/* Release an expired session''')
us=sub(u.read_text(),'''\t\tscale_up = 0;
\t\tif (host->irq_affinity_support)
\t\t\tufs_qcom_toggle_pri_affinity(host->hba, false);''','''\t\tscale_up = 0;
\t\tif (host->irq_affinity_support)
\t\t\tufs_qcom_toggle_pri_affinity(host->hba, false);
\t\t/* IRQ-only boost: no frequency floor to release. Failed
\t\t * QoS updates leave cur_freq_vote set and still retry.
\t\t */
\t\tif (!host->cur_freq_vote)
\t\t\tgoto out;''')
zs=sub(z.read_text(),'if (val != page[last_pos] || val != page[(last_pos + 1) / 2] ||',
'''/* Probe the already hot first word pair before fetching distant
\t * lines. Check the tail pair for pages padded at both edges.
\t */
\tif (val != page[1] || val != page[last_pos] || val != page[last_pos - 1] ||
\t    val != page[(last_pos + 1) / 2] ||''')
def body(s,decl):
    i=s.index(decl)
    return s[i:s.index('\n}',i)+2]+'\n'
c='''
#include <stdbool.h>
#include <stdint.h>
#include <assert.h>
typedef uint64_t u64;
typedef int64_t s64;
#define min(a,b) ((a)<(b)?(a):(b))
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
'''
for macro in ('FLOOR','MIN_BUSY'):
    c+=re.search(r'(?m)^#define '+macro+r'\s+[0-9]+',gs)[0]+'\n'
for s,decl in [(ws,'static unsigned int marble_contact_ms('),(gs,'static unsigned int marble_idle_us('),(gs,'static bool marble_quiet_bin('),(gs,'static bool marble_light_window('),(zs,'static bool page_same_filled(')]:
    c+=body(s,decl)
c+='''
int main(void){
 unsigned long a[PAGE_SIZE/sizeof(long)]={0}, val;
 for(unsigned fill=0;fill<2;fill++){
  for(unsigned i=0;i<ARRAY_SIZE(a);i++)a[i]=fill;
  assert(page_same_filled(a,&val)&&val==fill);
  for(unsigned i=0;i<ARRAY_SIZE(a);i++){
   a[i]^=1; assert(!page_same_filled(a,&val));a[i]^=1;
  }
 }
 for(unsigned ms=0;ms<400;ms++){
  for(unsigned p=0;p<4;p++){
   assert(marble_contact_ms(ms,p,0,5000)==ms);
   assert(marble_contact_ms(ms,p,100,250100)==ms);
   unsigned cap=p==1?40:p==3?56:p==2?ms:HZ==250?32:34;
   assert(marble_contact_ms(ms,p,20,110020)==min(ms,cap));
  }
 }
 assert(marble_idle_us(0,3)==49998 && marble_idle_us(1,3)==83334);
 assert(!marble_quiet_bin(166667,100,2000,3,83334));
 assert(marble_quiet_bin(166668,100,2000,3,83334));
 assert(!marble_quiet_bin(200000,1000,2000,3,83334));
 assert(!marble_quiet_bin(200000,100,2000,2,66667));
 assert(marble_light_window(50000,2000,10000,400,1));
 assert(!marble_light_window(50000,2000,10000,401,1));
}
'''
with tempfile.TemporaryDirectory() as d:
    for hz,page in [(100,4096),(250,4096),(300,16384),(1000,65536)]:
        subprocess.run(['cc','-DHZ='+str(hz),'-DPAGE_SIZE='+str(page),'-O2','-Wall','-Werror','-xc','-','-o',d+'/test'],input=c,text=True,check=True)
        subprocess.run([d+'/test'],check=True)
for path,data in [(w,ws),(g,gs),(v,vs),(u,us),(z,zs)]:path.write_text(data)
print('113: WALT, GPU and ZRAM boundary checks passed')
