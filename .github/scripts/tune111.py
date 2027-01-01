"""Apply after the 108 checks. Refuse partial or ambiguous source matches."""
from pathlib import Path
import subprocess, tempfile

def edit(path, *pairs):
    p=Path(path)
    s=p.read_text()
    for old,new in pairs:
        if s.count(old)!=1:
            raise RuntimeError((path,old,s.count(old)))
        s=s.replace(old,new)
    p.write_text(s)

w='src/kernel/sched/walt/input-boost.c'
edit(w,('if (profile > 1 && code != ABS_MT_ORIENTATION &&',
'''/* A slot selects the next contact. Keep the budget for tracking
	 * or movement, including in the performance profiles.
	 */
	if (profile > 1 && code != ABS_MT_SLOT && code != ABS_MT_TOOL_TYPE &&
	    code != ABS_MT_ORIENTATION &&'''),
('''	if (!READ_ONCE(sysctl_input_boost_ms) || work_pending(&input_boost_work))''',
'''	/* An empty relative report does not move a mouse or wheel. */
	if (type == EV_REL && !value)
		return;

	if (!READ_ONCE(sysctl_input_boost_ms) || work_pending(&input_boost_work))'''))

g='src/drivers/devfreq/governor_msm_adreno_tz.c'
edit(g,('''	if (stats->private_data)
		context_count =  *((int *)stats->private_data);

''',''),
('''		val = __secure_tz_update_entry3(level, priv->bin.total_time,''',
'''		/* Only the TZ decision consumes the context count. */
		if (stats->private_data)
			context_count = READ_ONCE(*(int *)stats->private_data);
		val = __secure_tz_update_entry3(level, priv->bin.total_time,'''),
('''	idle = marble_idle_us(priv->bin.busy_time, profile);
	if (!stats->busy_time && priv->bin.total_time >= idle &&''',
'''	idle = stats->busy_time ? 0 : marble_idle_us(priv->bin.busy_time, profile);
	if (idle && priv->bin.total_time >= idle &&'''),
('''return profile <= 1 && total >= 33334 && recent >= FLOOR &&''',
'''return profile <= 1 && total >= 4U * (1000000U / 120U) && recent >= FLOOR &&'''))

u='src/drivers/ufs/host/ufs-qcom.c'
edit(u,('''	spin_lock_irq(&ufs_monitor_lock);
	low = host->min_boost_thres;
	high = host->max_boost_thres;
	spin_unlock_irq(&ufs_monitor_lock);''','''	/* An empty interval always retires votes, independently of
	 * thresholds. Avoid disabling IRQs for the final monitor tick.
	 */
	if (cur_thres) {
		spin_lock_irq(&ufs_monitor_lock);
		low = host->min_boost_thres;
		high = host->max_boost_thres;
		spin_unlock_irq(&ufs_monitor_lock);
	} else {
		low = high = 0;
	}'''))
v='modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c'
edit(v,('''		/* skip for session where no input is there to process */
		if (!temp->max_input_data_size)
			continue;

		/* skip inactive session bus bandwidth */''','''		/* A different stream can recalculate the shared bus during a
		 * short input gap. Keep a live decoder's last bandwidth until
		 * its existing inactivity deadline. Never retain a turbo vote.
		 */
		if (!temp->max_input_data_size &&
		    (!temp->active || !is_decode_session(temp) ||
		     temp->power.power_mode == VIDC_POWER_TURBO))
			continue;

		/* skip inactive session bus bandwidth */'''))
z='src/drivers/block/zram/zram_drv.c'
p=Path(z).read_text()
i=p.index('static bool page_same_filled(')
j=p.index('\n}',i)+2
old=p[i:j]
assert 'pos += 4' in old and 'page[3 * (last_pos + 1) / 4]' in old
new=old[:old.index('	/* Keep the cheap edge rejection.')]+'''	/* One aligned group per iteration. The leading sample probes
	 * above still reject mixed pages before the full walk.
	 */
	for (pos = 0; pos <= last_pos; pos += 8) {
		unsigned long a = (page[pos] ^ val) | (page[pos + 1] ^ val);
		unsigned long b = (page[pos + 2] ^ val) | (page[pos + 3] ^ val);
		unsigned long c = (page[pos + 4] ^ val) | (page[pos + 5] ^ val);
		unsigned long d = (page[pos + 6] ^ val) | (page[pos + 7] ^ val);

		if (a | b | c | d)
			return false;
	}
	*element = val;
	return true;
}'''
edit(z,(old,new))
with tempfile.TemporaryDirectory() as tmp:
    for size in [4096,16384,65536]:
        test='#include <assert.h>\n#include <stdbool.h>\n'+old.replace('page_same_filled','reference')+'\n'+new+'''
int main(void) {
 unsigned long a[PAGE_SIZE/sizeof(long)]={0},b,c;
 for(unsigned int pass=0;pass<3;pass++) {
  for(int i=0;i<PAGE_SIZE/sizeof(long);i++)a[i]=pass==0?0:pass==1?~0UL:0x123456789abcdef0UL;
  assert(reference(a,&b) && page_same_filled(a,&c) && b==c);
  for(int i=0;i<PAGE_SIZE/sizeof(long);i++){
   a[i]^=1UL<<(i%63);
   assert(!page_same_filled(a,&c));
   a[i]^=1UL<<(i%63);
  }
 }
}'''
        subprocess.run(['cc','-Wall','-Werror','-O2',f'-DPAGE_SIZE={size}','-xc','-','-o',tmp+'/pages'],input=test,text=True,check=True)
        subprocess.run([tmp+'/pages'],check=True)
print('111: contact, GPU, UFS, decoder and ZRAM applied; all word offsets verified')
