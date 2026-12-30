from pathlib import Path
def edit(path,*pairs):
    p=Path(path)
    s=p.read_text()
    for old,new in pairs:
        assert s.count(old)==1,(path,old)
        s=s.replace(old,new)
    p.write_text(s)
edit('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c',
('''	inst->max_input_data_size = data_size;
	/* An empty poll''','''	/* Remember a short empty gap separately from expiry. The next
	 * input still needs a fresh vote even if the session stayed active.
	 */
	if (data_size && !inst->max_input_data_size)
		scale_buses = true;
	inst->max_input_data_size = data_size;
	/* An empty poll'''),
('''		inst->active = false;
	} else if (!inst->active)''','''		if (retire)
			inst->active = false;
	} else if (!inst->active)'''))
edit('src/drivers/devfreq/governor_msm_adreno_tz.c',
('''	for (i = 0; adreno_tz_attr_list[i] != NULL; i++)
		device_create_file''','''	/* Sysfs samples must belong to this governor lifetime. */
	spin_lock(&sample_lock);
	acc_total = 0;
	acc_relative_busy = 0;
	spin_unlock(&sample_lock);
	spin_lock(&suspend_lock);
	suspend_time = 0;
	suspend_start = 0;
	spin_unlock(&suspend_lock);
	for (i = 0; adreno_tz_attr_list[i] != NULL; i++)
		device_create_file'''),
('''			/* Collect the start sample for suspend time */
			suspend_start = (u64)ktime_to_ms(ktime_get());''','''			/* Duplicate notifications must not truncate an interval. */
			if (!suspend_start)
				suspend_start = (u64)ktime_to_ms(ktime_get());'''))
edit('src/drivers/ufs/host/ufs-qcom.c',
('''	if (cur_thres > READ_ONCE(host->max_boost_thres) && !host->cur_freq_vote) {''','''	unsigned int low, high;

	/* Pair the sample with one consistent sysfs threshold pair.
	 * Release before QoS or affinity changes.
	 */
	spin_lock_irq(&ufs_monitor_lock);
	low = host->min_boost_thres;
	high = host->max_boost_thres;
	spin_unlock_irq(&ufs_monitor_lock);
	if (cur_thres > high && !host->cur_freq_vote) {'''),
('cur_thres < READ_ONCE(host->min_boost_thres)','cur_thres < low'))
edit('src/drivers/block/zram/zram_drv.c',
('''	for (index = 0; index < num_pages; index++)
		zram_free_page(zram, index);''','''	/* Reset may walk millions of slots including unallocated ones. */
	for (index = 0; index < num_pages; index++) {
		if (!(index & 255))
			cond_resched();
		zram_free_page(zram, index);
	}'''))
edit('src/kernel/sched/walt/input-boost.c',
('''	if (type == EV_SW ||''','''	/* Finger-count metadata on direct MT panels can precede a real
	 * tracking ID. Do not spend the contact budget on that report.
	 */
	if (type == EV_KEY && (code == BTN_TOOL_FINGER ||
	    code == BTN_TOOL_DOUBLETAP || code == BTN_TOOL_TRIPLETAP ||
	    code == BTN_TOOL_QUADTAP || code == BTN_TOOL_QUINTTAP) &&
	    test_bit(INPUT_PROP_DIRECT, handle->dev->propbit) &&
	    test_bit(ABS_MT_TRACKING_ID, handle->dev->absbit))
		return;

	if (type == EV_SW ||'''))
