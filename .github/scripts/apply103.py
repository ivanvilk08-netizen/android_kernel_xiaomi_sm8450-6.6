"""Marble 103, after the 102 sources and regression suite."""
from pathlib import Path

def edit(path, old, new):
    p=Path(path)
    s=p.read_text()
    assert s.count(old)==1, (path, old)
    p.write_text(s.replace(old,new))

v='modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c'
edit(v,'u32 data_size = 0;\n\n\tif (!inst || !inst->core)', '''u32 data_size = 0;
	bool retire = false;

	if (!inst || !inst->core)''')
edit(v,'''	if (!data_size)
		inst->active = false;
	else if (!inst->active) {''','''	if (!data_size) {
		/* Avoid dropping bandwidth on a short gap with work in flight.
		 * Recompute the aggregate once on an expired active session.
		 */
		retire = inst->active &&
			!is_active_session(inst->last_qbuf_time_ns, ktime_get_ns());
		inst->active = false;
	} else if (!inst->active) {''')
edit(v,'''	if (!data_size)
		return 0;

	if (marble_scale_clocks''','''	if (!data_size) {
		/* The aggregate helper takes core->lock itself. */
		if (retire && msm_vidc_set_buses(inst))
			i_vpr_e(inst, "failed to retire idle bus vote\\n");
		return 0;
	}

	if (marble_scale_clocks''')
g='src/drivers/devfreq/governor_msm_adreno_tz.c'
edit(g,'if (!profile && recent && busy * 800 < total)', 'if (profile <= 1 && recent && busy * 800 < total)')
edit(g,'Only the lowest profile may retire a tiny remainder after','Both power-saving profiles can retire a tiny remainder after')
w='src/kernel/sched/walt/input-boost.c'
edit(w,'if (type == EV_SYN || type == EV_MSC || type == EV_LED ||','''/* Switch reports and automatic key repeats carry no new press.
	 * Preserve repeats in performance and game profiles.
	 */
	if (type == EV_SW || (type == EV_KEY && value == 2 &&
			      READ_ONCE(marble_profile) <= 1))
		return;

	if (type == EV_SYN || type == EV_MSC || type == EV_LED ||''')
