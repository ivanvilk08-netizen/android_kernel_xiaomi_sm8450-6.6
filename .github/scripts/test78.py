from pathlib import Path
import tempfile,subprocess
def fn(src,sig):
 a=src.index(sig)
 return src[a:src.index('\n}',a)+2]
v=Path('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c').read_text()
z=Path('src/drivers/block/zram/zram_drv.c').read_text()
d=Path('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c').read_text()
s=fn(z,'static ssize_t recompress_store(')
assert s.index('down_read(&zram->init_lock)')<s.index('nr_pages = zram->disksize')
assert v.count('!core->dt->allowed_clks_tbl_size)')>=2
assert 'return msm_vidc_set_clocks(inst);' in v
body=r"""
#include <stdint.h>
#include <limits.h>
#include <stdio.h>
#include <stdbool.h>
#include <assert.h>
#include <errno.h>
typedef uint64_t u64;
typedef unsigned u32;
struct msm_vidc_core;
struct msm_vidc_inst {
 struct msm_vidc_core *core;
 struct msm_vidc_inst *next;
 bool active,rt;
 int last_qbuf_time_ns,max_input_data_size;
 struct {int power_mode,ddr_bw,sys_cache_bw;} power;
};
struct platform {struct {int *bus_bw_nrt;} data;};
struct msm_vidc_core {struct platform *platform; struct msm_vidc_inst *instances;};
static int msm_vidc_ddr_bw,msm_vidc_llc_bw;
static u64 ddr,llcc;
#define d_vpr_e(...) ((void)0)
#define d_vpr_l(...) ((void)0)
#define mutex_lock(p) ((void)0)
#define mutex_unlock(p) ((void)0)
#define ktime_get_ns() 10
#define list_for_each_entry(x,h,l) for(x=*(h);x;x=x->next)
#define is_active_session(last,now) ((now)-(last)<5)
#define VIDC_POWER_TURBO 1
#define is_realtime_session(i) ((i)->rt)
#define venus_hfi_scale_buses(i,a,b) (ddr=(a),llcc=(b),0)
"""
body+=fn(v,'static int msm_vidc_set_buses(')
body+="""
#define max_t(t,a,b) ((t)(a)>(t)(b)?(t)(a):(t)(b))
struct zram {int comps[4];};
#define zram_get_priority(z,i) (index)
static int try_decode(struct zram *zram, unsigned index,unsigned prio,unsigned prio_max){
"""
a=z.index('	prio = max_t(u32, prio, zram_get_priority')
body+=z[a:z.index('	ret = zram_read_from_zspool',a)]+'return prio;}\n'
body+="""
struct panel {int panel_initialized;};
struct state {int bl_on,doze,lhbm_nits,hbm_active;};
#define dsi_panel_tx_cmd_set(p,c) return true
static bool dim(struct panel *panel,struct state *mi){
"""
s=fn(d,'static void dsi_panel_mi_dimming_work(')
body+=s[s.index('	if (panel->panel_initialized'):s.index('	mutex_unlock(')]+'return false;}\n'
body+=r"""
int main(void){
 int budget=40;
 struct platform p={{&budget}};
 struct msm_vidc_core c={.platform=&p};
 struct msm_vidc_inst b={&c,NULL,true,false,10,1,{0,20,10}};
 struct msm_vidc_inst a={&c,&b,true,true,10,1,{0,300,120}};
 c.instances=&a;
 for(int i=0;i<2;i++){
  assert(!msm_vidc_set_buses(i?&a:&b));
  assert(ddr==340 && llcc==160);
  assert(a.power.ddr_bw==300 && b.power.ddr_bw==20);
 }
 a.last_qbuf_time_ns=1;
 assert(!msm_vidc_set_buses(&b)&&ddr==40&&llcc==40);
 b.power.power_mode=1;
 assert(!msm_vidc_set_buses(&b)&&ddr==INT_MAX&&llcc==INT_MAX);
 for(unsigned mask=0;mask<16;mask++){
  struct zram z;
  for(int j=0;j<4;j++)z.comps[j]=mask&(1<<j);
  for(unsigned cur=0;cur<4;cur++)for(unsigned first=1;first<4;first++)
   for(unsigned stop=first+1;stop<=4;stop++){
    int want=0;
    for(unsigned i=first;i<stop;i++)if(i>cur&&z.comps[i]){want=i;break;}
    assert(try_decode(&z,cur,first,stop)==want);
   }
 }
 for(int i=0;i<32;i++){
  struct panel panel={i&1};
  struct state st={i&2,i&4,i&8,i&16};
  assert(dim(&panel,&st)==(i==3));
 }
 puts("Mixed RT/NRT, inactive, turbo, ZRAM priority matrix and panel states passed");
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'regress'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all','-x','c','-o',exe,'-'],input=body,text=True,check=True)
 subprocess.run([exe],check=True)
