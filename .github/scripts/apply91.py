from pathlib import Path
import re
def change(path, *pairs):
    p = Path(path)
    s = p.read_text()
    for before, after in pairs:
        assert s.count(before)==1, (path, before)
        s = s.replace(before,after)
    p.write_text(s)

change('src/kernel/sched/walt/walt_rt.c',
('''	if (unlikely(walt_disabled))
		return;

	wts = (struct walt_task_struct *) task->android_vendor_data1;''',
'''	if (unlikely(walt_disabled) || !ret || !lowest_mask)
		return;

	wts = (struct walt_task_struct *) task->android_vendor_data1;'''))
p=Path('src/kernel/sched/walt/walt_rt.c')
s=p.read_text()
pair='if (ret && lowest_mask && packing_cpu >= 0 &&\n	    walt_rt_task_fits_capacity(task, packing_cpu))'
assert s.count(pair)==2
p.write_text(s.replace(pair,'if (ret && lowest_mask && packing_cpu >= 0 && packing_cpu < WALT_NR_CPUS)'))

change('src/drivers/ufs/host/ufs-qcom.c',
('cur_thres < host->min_boost_thres && host->cur_freq_vote',
 '(!cur_thres || cur_thres < READ_ONCE(host->min_boost_thres)) && host->cur_freq_vote'),
('cur_thres > host->max_boost_thres','cur_thres > READ_ONCE(host->max_boost_thres)'),
('host->boost_monitor_timer = val;', '''/* A zero delay would requeue the monitor continuously. */
	if (!val)
		return -EINVAL;
	WRITE_ONCE(host->boost_monitor_timer, val);'''),
('host->min_boost_thres = val;', 'WRITE_ONCE(host->min_boost_thres, val);'),
('host->max_boost_thres = val;', 'WRITE_ONCE(host->max_boost_thres, val);'))
p=Path('src/drivers/ufs/host/ufs-qcom.c')
s=p.read_text()
assert s.count('msecs_to_jiffies(host->boost_monitor_timer)')==2
p.write_text(s.replace('msecs_to_jiffies(host->boost_monitor_timer)','msecs_to_jiffies(READ_ONCE(host->boost_monitor_timer))'))

change('src/fs/f2fs/gc.c',
('if (f2fs_readonly(sbi->sb)) {\n\t\t\tif (foreground)',
 'if (f2fs_readonly(sbi->sb)) {\n\t\t\tif (!foreground)\n\t\t\t\tincrease_sleep_time(gc_th, &wait_ms);\n\t\t\tif (foreground)'))
change('src/drivers/block/zram/zram_drv.c',
('''		if (!zram_allocated(zram, index) ||
		    zram_test_flag(zram, index, ZRAM_WB) ||
		    zram_test_flag(zram, index, ZRAM_UNDER_WB) ||
		    zram_test_flag(zram, index, ZRAM_SAME)) {''',
'''		/* WB and SAME are excluded even when allocated. Empty slots
		 * need only the size test while the slot is locked.
		 */
		if (!zram_get_obj_size(zram, index) ||
		    zram_test_flag(zram, index, ZRAM_WB) ||
		    zram_test_flag(zram, index, ZRAM_UNDER_WB) ||
		    zram_test_flag(zram, index, ZRAM_SAME)) {'''))
change('src/drivers/devfreq/governor_msm_adreno_tz.c',
('busy = stats->busy_time;\n\t\tif (stats->current_frequency != peak)',
 '''busy = min_t(u64, stats->busy_time, stats->total_time);
		if (peak && stats->current_frequency < peak)'''))
m='modules/qcom/opensource/'
change(m+'graphics-kernel/kgsl_pwrscale.c',
('stat->busy_time = pwrscale->accum_stats.busy_time;',
 '''/* Bound both GPU and bus consumers to the same sampling window. */
	stat->busy_time = min_t(u64, pwrscale->accum_stats.busy_time,
				stat->total_time);'''))
change(m+'touch-drivers/goodix_berlin_driver/goodix_ts_core.c',
('''case DRM_PANEL_EVENT_UNBLANK:
		if (notification->notif_data.early_trigger) {
			flush_workqueue(core_data->power_wq);''',
'''case DRM_PANEL_EVENT_UNBLANK:
		if (notification->notif_data.early_trigger) {
			if (core_data->gesture_wq)
				cancel_delayed_work(&core_data->gesture_work);
			flush_workqueue(core_data->power_wq);'''),
('''	if (ret) {
		ts_err("esd check failed");''',
'''	if (ret) {
		if (!atomic_read(&ts_esd->esd_on) || atomic_read(&cd->suspended))
			return;
		ts_err("esd check failed");'''))
change(m+'display-drivers/msm/dsi/dsi_panel_mi.c',
('if (!track_dbv || !rc)\n\t\tmi->doze_active = target;',
'''if (!rc)
		mi->doze_active = target;
	else if (track_dbv)
		mi->aod_als_dbv = 0;'''),
('''	return dsi_panel_mi_set_doze(panel, true);
}''',
'''	/* Coalesce only explicit repeated requests on the native AOD path.
	 * A failed transfer invalidates the cache. Modesets always reapply.
	 */
	if (value && mi->doze_active == DSI_PANEL_MI_DOZE_LBM &&
	    !mi->doze_fallback_active && mi->aod_als_ceiling &&
	    mi->aod_als_ceiling <= mi->doze_lbm_dbv &&
	    mi->aod_als_dbv == mi->aod_als_ceiling && panel->panel_of_node &&
	    of_property_read_bool(panel->panel_of_node, "mi,doze-coalesce-capped"))
		return 0;
	return dsi_panel_mi_set_doze(panel, true);
}'''))
p=Path('src/drivers/power/supply/qti_battery_charger.c')
s=p.read_text()
a=s.index('static int battery_chg_remove(')
b=s.index('\n\treturn 0;',a)
t=s[a:b]
t=t.replace('device_init_wakeup(bcdev->dev, false);','''#ifndef CONFIG_MI_CHARGER_M81
	charger_unreg_notifier(&bcdev->chg_nb);
#endif
#if defined(CONFIG_OF) && defined(CONFIG_DRM_PANEL)
	cancel_delayed_work_sync(&bcdev->panel_notify_register_work);
	if (bcdev->support_dual_panel)
		cancel_delayed_work_sync(&bcdev->panel_sec_notify_register_work);
#endif
	device_init_wakeup(bcdev->dev, false);''').replace('\t#ifndef CONFIG_MI_CHARGER_M81','#ifndef CONFIG_MI_CHARGER_M81')
t=t.replace('class_unregister(&bcdev->battery_class);','bcdev->debug_work_en = 0;')
t=t.replace('if (active_panel && !IS_ERR(cookie))','if (active_panel && !IS_ERR_OR_NULL(cookie))').replace('active_panel_sec && !IS_ERR(cookie1)','active_panel_sec && !IS_ERR_OR_NULL(cookie1)')
t+='''#if defined(CONFIG_OF) && defined(CONFIG_DRM_PANEL)
	cancel_work_sync(&bcdev->notify_blankstate_work);
#endif
	cancel_work_sync(&bcdev->pen_notifier_work);
	cancel_work_sync(&bcdev->current_battery_level_notifier_work);
	cancel_delayed_work_sync(&bcdev->charger_debug_info_print_work);
#if defined(CONFIG_BQ_FG_UPDATE)
	cancel_delayed_work_sync(&bcdev->batt_update_work);
#endif
	cancel_delayed_work_sync(&bcdev->xm_prop_change_work);
	class_unregister(&bcdev->battery_class);
'''
s=s[:a]+t+s[b:]
s=s.replace('state = blank_state & sec_blank_state;', 'state = READ_ONCE(blank_state) & READ_ONCE(sec_blank_state);')
s=re.sub(r'^(\t+)(sec_blank_state|blank_state) = ([01]);',r'\1WRITE_ONCE(\2, \3);',s,flags=re.M)
s=re.sub(r'printk\(KERN_ERR ("%s(?:, (?:primary|second) blank_state|:write BLANK_STATE =))',r'pr_debug(\1',s)
s=s.replace('\tprintk(KERN_ERR "%s:write BLANK_STATE sucdess\\n", __func__);\n','')
p.write_text(s)

p=Path('src/drivers/usb/typec/ucsi/ucsi_qti_glink.c')
s=p.read_text()
s=s.replace('struct ucsi_dev {','struct ucsi_dev {\n\tstruct mutex lifecycle_lock;\n\tbool stopping;')
s=s.replace('mutex_init(&udev->state_lock);','mutex_init(&udev->state_lock);\n\tmutex_init(&udev->lifecycle_lock);\n\tudev->dev = dev;')
a=s.index('\tif (udev->ucsi) {',s.index('static int ucsi_setup('))
b=s.index('\tudev->ucsi = ucsi_create',a)
s=s[:a]+'''	mutex_lock(&udev->state_lock);
	if (udev->ucsi || atomic_read(&udev->state) == PMIC_GLINK_STATE_DOWN) {
		mutex_unlock(&udev->state_lock);
		return 0;
	}
'''+s[b:]
a=s.index('\tif (!udev->ucsi) {',s.index('static void ucsi_qti_unregister_work('))
b=s.index('\n}',a)
s=s[:a]+'''	struct ucsi *ucsi;

	mutex_lock(&udev->state_lock);
	ucsi = udev->ucsi;
	udev->ucsi = NULL;
	mutex_unlock(&udev->state_lock);
	if (ucsi) {
		ucsi_unregister(ucsi);
		ucsi_destroy(ucsi);
	}
	cancel_work_sync(&udev->notify_work);
	ucsi_qti_clean_notification(udev);'''+s[b:]
a=s.index('\tmutex_lock(&udev->state_lock);',s.index('static void ucsi_qti_state_cb('))
b=s.index('\n}',a)
s=s[:a]+'''	mutex_lock(&udev->lifecycle_lock);
	if (udev->stopping) {
		mutex_unlock(&udev->lifecycle_lock);
		return;
	}
'''+s[a:b]+'''
	mutex_unlock(&udev->lifecycle_lock);'''+s[b:]
a=s.index('static int ucsi_probe(')
s=s[:a]+'''static void ucsi_qti_stop(struct ucsi_dev *udev)
{
	mutex_lock(&udev->lifecycle_lock);
	udev->stopping = true;
	atomic_set(&udev->state, PMIC_GLINK_STATE_DOWN);
	mutex_unlock(&udev->lifecycle_lock);
	cancel_work_sync(&udev->setup_work);
	cancel_work_sync(&udev->unregister_work);
	ucsi_qti_unregister_work(&udev->unregister_work);
}

'''+s[a:]
s=s.replace('rc = ucsi_setup(udev);\n\tif (rc) {','rc = ucsi_setup(udev);\n\tif (rc) {\n\t\tucsi_qti_stop(udev);')
a=s.index('\tcancel_work_sync(&udev->notify_work);',s.index('static int ucsi_remove('))
b=s.index('\trc = pmic_glink_unregister_client',a)
s=s[:a]+'\tucsi_qti_stop(udev);\n\n'+s[b:]
p.write_text(s)
