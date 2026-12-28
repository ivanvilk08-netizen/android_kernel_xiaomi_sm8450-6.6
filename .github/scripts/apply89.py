"""Marble 89 source changes after display87 and the early Goodix guard."""
from pathlib import Path
def edit(path,*pairs):
 p=Path(path)
 s=p.read_text()
 for old,new in pairs:
  assert s.count(old)==1,(path,old)
  s=s.replace(old,new)
 p.write_text(s)

# Adapt report-rate suspend logic from Evolution-X-Devices/kernel_xiaomi_sm8450-modules
# 6d7431efb8a676710e42f44f5c23652be9308abc. Keep the two AMD workqueues.
edit('modules/qcom/opensource/touch-drivers/goodix_berlin_driver/goodix_ts_core.c',
 ('ts_core->hw_ops->switch_report_rate(ts_core, value);','''if (atomic_read(&ts_core->suspended))
			WRITE_ONCE(ts_core->high_report_rate, value != 0);
		else
			ts_core->hw_ops->switch_report_rate(ts_core, value != 0);'''),
 ('if (core_data->high_report_rate) {','if (READ_ONCE(core_data->high_report_rate)) {'),
 ('!ts_core->gesture_wq)','!ts_core->gesture_wq || !atomic_read(&ts_core->suspended))'),
 ('		ts_err("cannot create gesture work thread");','''		destroy_workqueue(cd->power_wq);
		cd->power_wq = NULL;
		ts_err("cannot create gesture work thread");'''),
 ('		core_module_prob_sate = CORE_MODULE_REMOVED;', '''		/* Stop panel callbacks first. A resume worker can re-enable IRQ. */
		if (core_data->power_wq) {
			cancel_work_sync(&core_data->suspend_work);
			cancel_work_sync(&core_data->resume_work);
			destroy_workqueue(core_data->power_wq);
			core_data->power_wq = NULL;
		}
		if (core_data->gesture_wq) {
			destroy_workqueue(core_data->gesture_wq);
			core_data->gesture_wq = NULL;
		}
		if (atomic_read(&core_data->irq_enabled))
			hw_ops->irq_enable(core_data, false);
		if (core_data->irq > 0)
			synchronize_irq(core_data->irq);
		core_module_prob_sate = CORE_MODULE_REMOVED;'''))
edit('src/kernel/sched/walt/input-boost.c',
 ('if (profile > 1 || type != EV_ABS || code == ABS_MT_TRACKING_ID)','''if (type != EV_ABS || code == ABS_MT_TRACKING_ID)
		return false;
	/* On direct MT devices shape-only jitter is not a swipe.
	 * Keep X/Y motion for the performance and gaming profiles.
	 */
	if (profile > 1 && code != ABS_MT_TOUCH_MAJOR &&
	    code != ABS_MT_TOUCH_MINOR && code != ABS_MT_PRESSURE)'''),
 ('if (now - last < marble_input_us())','if (last && now - last < marble_input_us())'))
edit('src/drivers/devfreq/governor_msm_adreno_tz.c',
 ('static unsigned int marble_idle_us(u64 busy)','static unsigned int marble_idle_us(u64 busy, unsigned int id)'),
 ('	unsigned int id = READ_ONCE(marble_profile);',''),
 ('	u64 busy_time;\n\n	if (!priv)', '	u64 busy_time;\n	unsigned int profile, idle, scale;\n\n	if (!priv)'),
 ('''	busy_time = (u64)stats->busy_time * READ_ONCE(priv->mod_percent);
	do_div(busy_time, 100);''','''	scale = READ_ONCE(priv->mod_percent);
	busy_time = stats->busy_time;
	if (busy_time && scale != 100) {
		busy_time *= scale;
		do_div(busy_time, 100);
	}'''),
 ('''	if (stats->total_time && !stats->busy_time &&
	    priv->bin.total_time >= marble_idle_us(priv->bin.busy_time) &&
	    marble_quiet_bin(priv->bin.total_time, priv->bin.busy_time,
			     stats->total_time, READ_ONCE(marble_profile),
			     marble_idle_us(priv->bin.busy_time))) {''','''	profile = READ_ONCE(marble_profile);
	idle = marble_idle_us(priv->bin.busy_time, profile);
	if (!stats->busy_time && priv->bin.total_time >= idle &&
	    marble_quiet_bin(priv->bin.total_time, priv->bin.busy_time,
			     stats->total_time, profile, idle)) {'''),
 ('				READ_ONCE(marble_profile)))','				profile))'))
edit('modules/qcom/opensource/display-drivers/msm/dsi/dsi_panel_mi.c',
 ('	return dsi_panel_mi_apply_doze(panel, mi->doze_active, false, false);','''	/* A thermal cap can force HBM to LBM. Re-evaluate the saved
	 * request when relaxing it, still applying the new ceiling.
	 */
	if (panel->panel_of_node &&
	    of_property_read_bool(panel->panel_of_node, "mi,doze-restore-request"))
		return dsi_panel_mi_apply_doze(panel, dsi_panel_mi_doze_target(mi),
						false, false);
	return dsi_panel_mi_apply_doze(panel, mi->doze_active, false, false);'''))
