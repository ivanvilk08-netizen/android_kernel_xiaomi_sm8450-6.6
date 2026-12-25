from pathlib import Path
import subprocess,sys,tempfile
root=Path(sys.argv[1])
def frag(path,start,end):
 s=(root/path).read_text()
 i=s.index(start)
 return s[i:s.index(end,i)]
d="modules/qcom/opensource/display-drivers/msm/"
panel=frag(d+"sde/sde_connector.c","if (!c_conn->allow_bl_update) {\n\t\tu32 max_ui",'\n\tSDE_DEBUG("bl_scale')
sync=frag(d+"dsi/dsi_panel_mi.c","if (mi->bl_sync_threshold &&","\n\tif (!mi->hbm_reg53)")
gpu=frag("src/drivers/devfreq/governor_msm_adreno_tz.c","if (stats->total_time && !stats->busy_time &&","\n\t\tlevel = devfreq_get_freq_level")
touch=frag("src/kernel/sched/walt/input-boost.c","if (type == EV_SYN ||","\n\tfor_each_possible_cpu(cpu)")
gc=frag("src/fs/f2fs/gc.c","wait_event_freezable_timeout(*wq,","if (sbi->sb->s_writers.frozen")
assert gc.index("if (kthread_should_stop())")<gc.index("if (f2fs_readonly")
assert 'if (!IS_ERR_VALUE(handle))' in (root/'src/drivers/block/zram/zram_drv.c').read_text()
c=r'''
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <linux/input.h>
typedef unsigned u32;
typedef unsigned long long u64;
#define READ_ONCE(a) (a)
#define min_t(t,x,y) ((x)<(y)?(x):(y))
#define mult_frac(x,y,z) ((x)*(y)/(z))
struct bl{u32 brightness,brightness_max_level,bl_max_level,bl_level;};
struct conn{u32 allow_bl_update,unset_bl_level,cap;};
#define sde_marble_aod_dbv_ceiling(c,b) ((c)->cap)
int update(struct bl *bl_config,struct conn *c_conn){
''' +panel+r'''
 return 0;
}
struct mi{unsigned bl_sync_threshold;bool bl_sync;};
#define dsi_panel_tx_cmd_set(p,c) err
void resync(struct mi *mi,u32 *bl_lvl,int err){
'''+sync+r'''
}
#define FLOOR 5000
#define MIN_BUSY 1000
#define marble_idle_us() 50000
struct sample{u32 busy_time,total_time;};
struct data{struct sample bin;};
int idle(struct sample *stats,struct data *priv){
'''+gpu+r'''
 return 1;}
 return 0;
}
int triggered;
void input(int type,int code,int value){
'''+touch+r'''
 triggered++;
}
int main(void){
 struct bl b={0,4095,4095,123};
 struct conn x={0,0,4095};
 for(unsigned i=0;i<=4095;i++){
  x.allow_bl_update=0;b.brightness=i;x.cap=4095;
  assert(update(&b,&x)==0 && x.unset_bl_level==i);
  if(!i)continue;
  x.allow_bl_update=1;update(&b,&x);assert(b.bl_level==i);
  x.cap=1023;update(&b,&x);assert(b.bl_level==(i>1023?1023:i));
 }
 struct mi m={327,false};u32 v=4095;
 resync(&m,&v,-EIO);assert(!m.bl_sync);resync(&m,&v,0);assert(m.bl_sync);
 v=327;resync(&m,&v,0);assert(!m.bl_sync);
 struct sample s={0,6000};struct data a={{300,50000}};
 assert(idle(&s,&a)&&!a.bin.busy_time);
 a.bin.busy_time=500;assert(!idle(&s,&a));a.bin.busy_time=1;s.busy_time=1;assert(!idle(&s,&a));
 input(EV_SYN,0,0);input(EV_KEY,1,0);input(EV_MSC,0,1);input(EV_ABS,ABS_MT_TRACKING_ID,-1);assert(!triggered);
 input(EV_KEY,1,1);input(EV_ABS,ABS_MT_POSITION_X,100);assert(triggered==2);
}
'''
with tempfile.TemporaryDirectory() as t:
 exe=Path(t)/'check'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-x','c','-o',exe,'-'],input=c,text=True,check=True)
 subprocess.run([exe],check=True)
print("4096 DBV requests, thermal cap, sync retry, GPU residual work, input events and GC stop checked")
