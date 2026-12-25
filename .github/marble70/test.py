"""Compile the edited branches against small host models."""
from pathlib import Path
import subprocess,sys,tempfile
base=Path(sys.argv[1])
def fragment(path,a,b):
    s=(base/path).read_text()
    i=s.index(a)
    return s[i:s.index(b,i)]
core=fragment("src/kernel/sched/walt/core_ctl.c","static inline int set_cluster_boost","int core_ctl_set_cluster_boost")
gpu=fragment("src/drivers/devfreq/governor_msm_adreno_tz.c","if (stats->total_time && !priv->bin.busy_time","/*\n\t * Do not waste")
bus=fragment("modules/qcom/opensource/graphics-kernel/kgsl_pwrscale.c","if (pwr->num_pwrlevels > 1 &&\n\t    (READ_ONCE","kgsl_bus_update(device, KGSL_BUS_VOTE_ON);")
wifi=fragment("modules/qcom/opensource/wlan/qcacld-3.0/core/hdd/src/wlan_hdd_power.c","if (status && !allow_power_save) {","\n\tif (hdd_cm_is_vdev_associated(adapter))")
code=r'''
#include <stdbool.h>
#include <errno.h>
#include <assert.h>
struct cluster_data { unsigned boost; };
''' + core + r'''
#define CEILING 50000
struct profile {int max_state; unsigned long freq_table[3];};
struct df {struct profile *profile;};
struct stat {unsigned long total_time,current_frequency;};
struct priv {struct {int busy_time,total_time;} bin;};
int devfreq_get_freq_level(struct df *d,unsigned long f){
 for(int i=0;i<d->profile->max_state;i++)if(d->profile->freq_table[i]==f)return i;
 return -1;
}
int idle(struct df *devfreq,struct priv *priv,struct stat *stats,unsigned long *freq){
 int level;
''' + gpu + r'''
 return 1;
}
#define READ_ONCE(x) (x)
struct power {int num_pwrlevels,thermal_pwrlevel,pmqos_max_pwrlevel,bus_mod,bus_ab_mbytes,bus_percent_ab;};
struct gpu {struct {struct {int percent_ab;} bus_profile;} pwrscale;};
int vote(struct power *pwr,struct gpu *device,int b,int ab_mbytes){
''' + bus + r'''
 return 1;
 }
 return 0;
}
#define hdd_exit() ((void)0)
int dhcp(int status,bool allow_power_save){
''' + wifi + r'''
 return allow_power_save ? 2 : 1;
}
int main(void){
 struct cluster_data c[3]={{0},{1},{1}};
 bool change=false;
 for(int i=0;i<3;i++)assert(!set_cluster_boost(&c[i],true,&change));
 assert(change);change=false;
 for(int i=0;i<3;i++)assert(!set_cluster_boost(&c[i],false,&change));
 assert(change);change=false;
 assert(set_cluster_boost(c,false,&change)==-EINVAL && !change);
 struct profile p={3,{900,600,300}};struct df d={&p};
 struct priv a={{0,49999}};struct stat st={1000,900};unsigned long f=900;
 assert(idle(&d,&a,&st,&f)==1 && f==900);
 a.bin.total_time++;a.bin.busy_time=1;
 assert(idle(&d,&a,&st,&f)==1 && f==900);
 a.bin.busy_time=0;
 assert(!idle(&d,&a,&st,&f)&&f==600&&!a.bin.total_time);
 a.bin.total_time=60000;st.current_frequency=f=300;
 assert(!idle(&d,&a,&st,&f)&&f==300);
 struct power h={3,2,0,0,100,0};struct gpu g={0};
 assert(vote(&h,&g,0,100)&&!h.bus_ab_mbytes);
 assert(!vote(&h,&g,0,100));
 h.thermal_pwrlevel=0;h.pmqos_max_pwrlevel=2;
 assert(!vote(&h,&g,0,100));
 h.pmqos_max_pwrlevel=0;
 assert(vote(&h,&g,0,100)&&h.bus_ab_mbytes==100);
 g.pwrscale.bus_profile.percent_ab=20;
 assert(vote(&h,&g,0,100)&&h.bus_percent_ab==20);
 h.num_pwrlevels=1;assert(!vote(&h,&g,0,100));
 assert(dhcp(-EINVAL,false)==-EINVAL&&dhcp(0,false)==1);
 assert(dhcp(-EINVAL,true)==2&&dhcp(0,true)==2);
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe=Path(tmp)/"policy"
    subprocess.run(["gcc","-x","c","-Wall","-Werror","-o",exe,"-"],input=code,text=True,check=True)
    subprocess.run([exe],check=True)
print("Core_CTL, idle GPU, thermal bus and DHCP branch checks passed")
