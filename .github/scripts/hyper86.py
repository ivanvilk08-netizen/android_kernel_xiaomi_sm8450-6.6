"""Apply after the pinned EvoX/Marble driver patches."""
from pathlib import Path
import subprocess, tempfile
p=Path('modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_core.c')
def once(s,old,new):
 assert s.count(old)==1,old
 return s.replace(old,new)
s=p.read_text()
s=once(s,'\tcd->init_stage = CORE_INIT_STAGE2;', '''\t/* Publish the initialized work item and queue to Xiaomi touch ioctls. */
\tsmp_store_release(&cd->init_stage, CORE_INIT_STAGE2);
\tts_info("marble86: Goodix stage2 ready");''')
s=once(s,'\tcd->init_stage = CORE_INIT_FAIL;', '\tsmp_store_release(&cd->init_stage, CORE_INIT_FAIL);')
s=once(s,'\t\tts_core->hw_ops->switch_report_rate(ts_core, value);','''\t\tif (smp_load_acquire(&ts_core->init_stage) != CORE_INIT_STAGE2)
\t\t\treturn -EAGAIN;
\t\tts_core->hw_ops->switch_report_rate(ts_core, value);''')
s=once(s,'\tqueue_delayed_work(ts_core->gesture_wq, &ts_core->gesture_work,','''\t/* Preserve early requests. Suspend consumes the cached flags.
\t * Only a fully initialized, suspended controller needs re-arming.
\t */
\tif (smp_load_acquire(&ts_core->init_stage) != CORE_INIT_STAGE2 ||
\t    !ts_core->gesture_wq)
\t\treturn 0;
\tqueue_delayed_work(ts_core->gesture_wq, &ts_core->gesture_work,''')
s=once(s,'\txiaomi_touch_deinit(core_data);','''\txiaomi_touch_deinit(core_data);
\tif (smp_load_acquire(&core_data->init_stage) == CORE_INIT_STAGE2 &&
\t    core_data->gesture_wq)
\t\tcancel_delayed_work_sync(&core_data->gesture_work);''')
assert s.index('INIT_DELAYED_WORK(&cd->gesture_work') < s.index('smp_store_release(&cd->init_stage, CORE_INIT_STAGE2)')
p.write_text(s)
fn=s[s.index('static int goodix_set_cur_value('):s.index('static int goodix_get_mode_value(')]
test=r"""
#include <errno.h>
#include <assert.h>
#include <stdbool.h>
#define ts_debug(...) ((void)0)
#define ts_err(...) ((void)0)
#define smp_load_acquire(p) __atomic_load_n(p,__ATOMIC_ACQUIRE)
#define GOODIX_NORMAL_GESTURE_DELAY_MS 20
#define msecs_to_jiffies(x) (x)
enum touch_mode { TOUCH_MODE_DOUBLETAP_GESTURE, TOUCH_MODE_SINGLETAP_GESTURE, TOUCH_MODE_FOD_PRESS_GESTURE, TOUCH_MODE_NONUI_MODE, TOUCH_MODE_REPORT_RATE };
enum { GESTURE_DOUBLE_TAP=1, GESTURE_SINGLE_TAP=2, GESTURE_FOD_PRESS=4, CORE_INIT_STAGE2=2 };
struct goodix_ts_core;
struct hw { void (*switch_report_rate)(struct goodix_ts_core *,int); };
struct goodix_ts_core { int init_stage,gesture_type,nonui_enabled,gesture_work; int *gesture_wq; struct hw *hw_ops; };
static int calls,rate;
static void change(struct goodix_ts_core *c,int v) {assert(c->init_stage==2);rate=v;}
static void queue_delayed_work(int *q,int *w,int delay) {assert(q && *w==1 && delay==20);calls++;}
""" + fn + r"""
int main(void) {
 struct hw hw={change};
 struct goodix_ts_core c={.init_stage=1,.hw_ops=&hw};
 assert(!goodix_set_cur_value(&c,TOUCH_MODE_DOUBLETAP_GESTURE,1));
 c.gesture_wq=&calls;
 assert(!goodix_set_cur_value(&c,TOUCH_MODE_SINGLETAP_GESTURE,1));
 assert(goodix_set_cur_value(&c,TOUCH_MODE_REPORT_RATE,120)==-EAGAIN);
 c.init_stage=0;
 assert(!goodix_set_cur_value(&c,TOUCH_MODE_NONUI_MODE,1));
 assert(!calls && !rate && c.gesture_type==3 && c.nonui_enabled);
 c.gesture_work=1;c.init_stage=2;
 assert(!goodix_set_cur_value(&c,TOUCH_MODE_SINGLETAP_GESTURE,0));
 assert(!goodix_set_cur_value(&c,TOUCH_MODE_REPORT_RATE,120));
 assert(calls==1 && c.gesture_type==1 && rate==120);
 assert(goodix_set_cur_value(&c,99,1)==-EINVAL && calls==1);
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=Path(d)/'test'
 subprocess.run(['gcc','-Wall','-Werror','-x','c','-','-o',exe],input=test.encode(),check=True)
 subprocess.run([exe],check=True)
print('Goodix early, partial, failed and ready state tests passed')
p=Path('src/fs/exec.c')
s=once(p.read_text(),'#include <trace/events/sched.h>','#include <linux/jiffies.h>\n#include <trace/events/sched.h>')
marker='\ttrace_sched_process_exec(current, old_pid, bprm);'
labels=['/init','/system/bin/init','/system/bin/vold','/system/bin/servicemanager','/system/bin/surfaceflinger','/system/bin/bootanimation','/system/bin/app_process64']
lines=['\t/* Fixed labels only, no command lines or userspace data. */',
       '\tif (unlikely(time_before(jiffies, INITIAL_JIFFIES + 180 * HZ)) && bprm->filename) {']
for name in labels:
 lines.extend(['\t\tif (!strcmp(bprm->filename, "'+name+'"))',
               '\t\t\tpr_info_once("marble86: exec '+name+'\\n");'])
lines.append('\t}')
p.write_text(once(s,marker,marker+'\n'+'\n'.join(lines)))
