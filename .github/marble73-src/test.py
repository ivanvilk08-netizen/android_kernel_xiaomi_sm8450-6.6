from pathlib import Path
import tempfile,subprocess
def fn(src,sig):
 a=src.index(sig)
 return src[a:src.index('\n}',a)+2]
c=Path("modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_core.c").read_text()
w=Path('src/kernel/sched/walt/input-boost.c').read_text()
body=r"""
#include <assert.h>
#include <errno.h>
#include <stdbool.h>
#include <stdio.h>
#include <string.h>
#define EPROBE_DEFER 517
struct device_node {int n;};
struct drm_panel {int n;};
static struct drm_panel *active_panel, usable;
static struct drm_panel *results[2];
static struct device_node nodes[]={{0},{1}};
static int refs;
#define of_count_phandle_with_args(n,a,b) 2
#define of_parse_phandle(n,k,i) (refs++,&nodes[i])
#define of_node_put(n) refs--
#define of_drm_find_panel(nd) results[(nd)->n]
#define PTR_ERR(v) ((long)(v))
#define IS_ERR(v) (PTR_ERR(v)<0)
#define IS_ERR_OR_NULL(v) (!(v)||IS_ERR(v))
static int lines[2],bits[2];
#define of_get_named_gpio(node,key,i) lines[strstr(key,"gpio-b")!=NULL]
#define gpio_is_valid(i) ((i)>=0)
#define gpio_get_value_cansleep(i) bits[i]
#define ts_info(...) ((void)0)
struct goodix_ts_board_data {char fw_name[64],cfg_bin_name[64];};
#define of_property_read_string(n,k,p) (*(p)=(k),0)
#define strscpy(d,s,n) snprintf(d,n,"%s",s)
struct work_struct {int x;};
struct cpufreq_policy {unsigned cpu, related_cpus;};
struct cpu_sync {unsigned input_boost_min;} sync_info[8];
struct freq_qos_request {int min;} qos_req[8];
#define per_cpu(v,i) v[i]
#define cpumask_first(m) __builtin_ctz(m)
#define pr_debug(...) ((void)0)
#define pr_err(...) assert(0)
#define pr_err_ratelimited(...) assert(0)
#define freq_qos_request_active(r) 1
#define FREQ_QOS_MIN_DEFAULT_VALUE 0
#define for_each_possible_cpu(i) for(i=0;i<8;i++)
static int freq_qos_update_request(struct freq_qos_request*r,int v){r->min=v;return 0;}
static bool sched_boost_active;
#define sched_set_boost(i) 0
"""
body+='\n'.join([fn(c,'static int goodix_check_dt('),fn(c,'static int goodix_parse_dt_panel_id('),fn(w,'static void boost_adjust_notify('),fn(w,'static void do_input_boost_rem(')])
body+=r"""
int main(void){
 struct goodix_ts_board_data b={0};
 results[0]=(void*)-EPROBE_DEFER;results[1]=(void*)-ENODEV;
 assert(goodix_check_dt(nodes)==-EPROBE_DEFER && !refs);
 results[1]=&usable;assert(!goodix_check_dt(nodes)&&active_panel==&usable&&!refs);
 lines[0]=-EPROBE_DEFER;lines[1]=1;
 assert(goodix_parse_dt_panel_id(nodes,&b)==-EPROBE_DEFER);
 lines[0]=0;bits[1]=-EIO;assert(goodix_parse_dt_panel_id(nodes,&b)==-EIO);
 for(int i=0;i<4;i++){
 bits[0]=i/2;bits[1]=i%2;
 assert(!goodix_parse_dt_panel_id(nodes,&b));
 assert(!strcmp(b.fw_name,i==1?"goodix,firmware-namea":"goodix,firmware-nameb"));
 assert(!strcmp(b.cfg_bin_name,i==1?"goodix,config-namea":"goodix,config-nameb"));
 }
 for(int mask=1;mask<256;mask++){
 for(int i=0;i<8;i++)if(mask&(1<<i)){
 struct cpufreq_policy p={i,mask};
 sync_info[i].input_boost_min=100+i;boost_adjust_notify(&p);
 for(int j=0;j<8;j++)assert(qos_req[j].min==(j==__builtin_ctz(mask)?100+i:0));
 }
 do_input_boost_rem(NULL);
 for(int j=0;j<8;j++)assert(!qos_req[j].min);
 }
 puts("Marble 73: both touch firmware paths, panel deferral, GPIO failures and 255 CPU masks passed");
}
"""
with tempfile.TemporaryDirectory() as td:
 path=td+'/test'
 subprocess.run(['gcc','-O2','-Wall','-Werror','-x','c','-o',path,'-'],input=body,text=True,check=True)
 subprocess.run([path],check=True)
