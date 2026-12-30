"""Compile the 105 vote aggregation and empty-queue branch against host stubs."""
import subprocess,tempfile
from pathlib import Path
src=Path('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c').read_text()
a=src.index('static int msm_vidc_set_buses(')
b=src.index('\n}',a)+2
i=src.index('int msm_vidc_scale_power(')
j=src.index('if (marble_scale_clocks',i)
c="""
#include <stdbool.h>
#include <limits.h>
#include <assert.h>
#include <errno.h>
typedef unsigned long long u64;
typedef unsigned int u32;
struct msm_vidc_buffer {u32 data_size; struct msm_vidc_buffer *next;};
struct msm_vidc_inst {
 struct msm_vidc_core *core;
 struct msm_vidc_inst *next;
 bool active,rt;
 u64 last_qbuf_time_ns;
 u32 max_input_data_size;
 struct {int power_mode,ddr_bw,sys_cache_bw;} power;
 struct {struct {struct msm_vidc_buffer *list;} input;} buffers;
};
struct platform {struct {int *bus_bw_nrt;} data;};
struct msm_vidc_core {struct platform *platform; struct msm_vidc_inst *instances; int lock;};
#define VIDC_POWER_TURBO 1
#define list_for_each_entry(x,head,node) for(x=*(head);x;x=x->next)
#define is_active_session(stamp,now) ((now)-(stamp)<100)
#define is_realtime_session(x) ((x)->rt)
#define ktime_get_ns() 500
#define max(x,y) ((x)>(y)?(x):(y))
#define mutex_lock(p) assert(!(*(p))++)
#define mutex_unlock(p) assert((*(p))--==1)
#define d_vpr_e(...)
#define d_vpr_l(...)
#define i_vpr_e(...)
static int clocks,fail;
static int msm_vidc_set_clocks(struct msm_vidc_inst *x){ assert(!x->core->lock); clocks++;return fail; }
static int calls,msm_vidc_ddr_bw,msm_vidc_llc_bw;
static u64 ddr,llcc;
static int venus_hfi_scale_buses(struct msm_vidc_inst *x,u64 d,u64 l){
 assert(!x->core->lock);
 calls++; ddr=d;llcc=l;return 0;
}
"""+src[a:b]+'\n'+src[i:j]+"""
 return scale_buses;
}
int main(void){
 int nrt=9;
 struct platform p={{&nrt}};
 struct msm_vidc_core core={.platform=&p};
 struct msm_vidc_inst old={.core=&core,.active=true,.last_qbuf_time_ns=1,.power={1,0,0}};
 struct msm_vidc_inst live={.core=&core,.rt=true,.active=true,.max_input_data_size=4,.last_qbuf_time_ns=490,.power={0,42,12}};
 core.instances=&old;old.next=&live;
 assert(!msm_vidc_scale_power(&old,false));
 assert(calls==1 && ddr==42 && llcc==12 && !old.active);
 assert(!msm_vidc_scale_power(&old,false) && calls==1);
 old.active=true;old.last_qbuf_time_ns=495;
 assert(!msm_vidc_scale_power(&old,false) && calls==1);
 struct msm_vidc_buffer buf={.data_size=100};
 old.buffers.input.list=&buf;
 assert(msm_vidc_scale_power(&old,false)==1 && old.active);
 old.buffers.input.list=0;old.last_qbuf_time_ns=1;
 live.power.power_mode=1;
 assert(!msm_vidc_scale_power(&old,false) && calls==2 && ddr==INT_MAX && llcc==INT_MAX);
 old.active=true;live.last_qbuf_time_ns=1;
 assert(!msm_vidc_scale_power(&old,false) && calls==3 && !ddr && !llcc);
 old.active=true;old.last_qbuf_time_ns=490;
 assert(!msm_vidc_scale_power(&old,false) && calls==3 && old.active);
 old.last_qbuf_time_ns=1;
 assert(!msm_vidc_scale_power(&old,false) && calls==4 && !old.active);
 assert(!msm_vidc_scale_power(&old,false) && calls==4);
 assert(clocks==4);
 old.active=true;fail=1;
 assert(!msm_vidc_scale_power(&old,false) && calls==5 && old.active);
 fail=0;
 assert(!msm_vidc_scale_power(&old,false) && calls==6 && !old.active && clocks==6);
 assert(!core.lock);
}
"""
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['cc','-x','c','-Wall','-Werror','-O2','-o',d+'/test','-'],input=c,text=True,check=True)
    subprocess.run([d+'/test'],check=True)
print('VIDC idle transition, retry on resume, concurrent realtime and turbo sessions passed')
