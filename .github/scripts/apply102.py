"""Apply reviewed 6.6 backports and board changes to the complete 101 tree."""
from pathlib import Path
import re
import subprocess
import tempfile

def apply_base():
    chunks = re.split(r'(?m)^From (?=[a-f0-9]{40}\n)',Path(__file__).with_name('base102.patch').read_text())[1:]
    assert len(chunks)==3
    for chunk in chunks:
        cmd=['git','-C','src','apply','--whitespace=error-all']
        data=chunk[chunk.index('--- a/'):].encode()
        if subprocess.run(cmd+['--check'],input=data,capture_output=True).returncode:
            subprocess.run(cmd+['--check','--reverse'],input=data,check=True)
            print('Already present',chunk[:40])
        else:
            subprocess.run(cmd,input=data,check=True)
            print('Base update',chunk[:40])

def edit(path,*pairs):
    p=Path(path)
    s=p.read_text()
    for before,after in pairs:
        assert s.count(before)==1,(path,before,s.count(before))
        s=s.replace(before,after)
    p.write_text(s)

apply_base()
edit('src/kernel/sched/walt/input-boost.c',
('static void do_input_boost(struct work_struct *work)\n{',
'''/* On a burst of contacts keep the first full boost and bound repeats
 * in the two low-power profiles. This worker cannot run concurrently
 * with itself. No input event is removed from the Android stream.
 */
static unsigned int marble_contact_ms(unsigned int limit, unsigned int profile,
				      s64 previous, s64 stamp)
{
	if (!previous || stamp <= previous || stamp - previous >= 250000 || profile > 1)
		return limit;
	return min(limit, profile ? 50U : 34U);
}

static void do_input_boost(struct work_struct *work)
{
	static s64 previous;'''),
('if (!marble_budget_ms(duration, stamp, ktime_to_us(ktime_get())))\n		return;',
'''duration = marble_contact_ms(duration, READ_ONCE(marble_profile), previous, stamp);
	if (!marble_budget_ms(duration, stamp, ktime_to_us(ktime_get())))
		return;
	previous = stamp;'''),
('if (profile > 1 && code != ABS_MT_TOUCH_MAJOR &&',
'''if (profile > 1 && code != ABS_MT_ORIENTATION &&
	    code != ABS_MT_WIDTH_MAJOR && code != ABS_MT_WIDTH_MINOR &&
	    code != ABS_MT_TOUCH_MAJOR &&'''))

edit('src/drivers/devfreq/governor_msm_adreno_tz.c',
('if (busy * 400 < total)\n		return total >= idle + idle / 2;',
'''/* Only the lowest profile may retire a tiny remainder after
	 * one window of accumulated samples. Require a new idle sample.
	 */
	if (!profile && recent && busy * 800 < total)
		return total >= idle;
	if (busy * 400 < total)
		return total >= idle + idle / 2;'''))

edit('src/drivers/block/zram/zram_drv.c',
('if (val != page[last_pos] || val != page[(last_pos + 1) / 2])',
'''if (val != page[last_pos] || val != page[(last_pos + 1) / 2] ||
	    val != page[(last_pos + 1) / 4] || val != page[3 * (last_pos + 1) / 4])'''))

u='src/drivers/ufs/host/ufs-qcom.c'
for low,high,op in [('min','max','>='),('max','min','<=')]:
    edit(u,(f"""	if (val {op} host->{high}_boost_thres)
		return -EINVAL;

	WRITE_ONCE(host->{low}_boost_thres, val);
	return count;""",f"""	/* Validate and commit against the same peer threshold. */
	spin_lock_irq(&ufs_monitor_lock);
	if (val {op} host->{high}_boost_thres) {{
		spin_unlock_irq(&ufs_monitor_lock);
		return -EINVAL;
	}}
	WRITE_ONCE(host->{low}_boost_thres, val);
	spin_unlock_irq(&ufs_monitor_lock);
	return count;"""))
for attr in ['min_boost_thres','max_boost_thres','boost_monitor_timer']:
    edit(u,('"%u\\n", host->'+attr+');','"%u\\n", READ_ONCE(host->'+attr+'));'))
edit(u,('dev_err(host->hba->dev, "fail set cpufreq-fmin,','dev_err_ratelimited(host->hba->dev, "fail set cpufreq-fmin,'))

v='modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c'
edit(v,
('int msm_vidc_set_clocks(struct msm_vidc_inst* inst)',
 'static int marble_set_clocks(struct msm_vidc_inst *inst, bool *refresh)'),
('''/* skip inactive session clock rate */
		if (!is_active_session(temp->last_qbuf_time_ns, curr_time_ns)) {
			temp->active = false;''','''/* Release an expired session's bus vote on this clock pass,
		 * even when the new session only queued an output buffer.
		 */
		if (!is_active_session(temp->last_qbuf_time_ns, curr_time_ns)) {
			if (temp->active && refresh)
				*refresh = true;
			temp->active = false;'''),
('static int msm_vidc_apply_dcvs(','''int msm_vidc_set_clocks(struct msm_vidc_inst *inst)
{
	return marble_set_clocks(inst, NULL);
}

static int msm_vidc_apply_dcvs('''),
('int msm_vidc_scale_clocks(struct msm_vidc_inst *inst)',
 'static int marble_scale_clocks(struct msm_vidc_inst *inst, bool *refresh)'),
('return msm_vidc_set_clocks(inst);','''return marble_set_clocks(inst, refresh);
}

int msm_vidc_scale_clocks(struct msm_vidc_inst *inst)
{
	return marble_scale_clocks(inst, NULL);'''),
('if (msm_vidc_scale_clocks(inst))','if (marble_scale_clocks(inst, &scale_buses))'),
('if (data_size && !inst->active) {','''if (!data_size)
		inst->active = false;
	else if (!inst->active) {'''))
