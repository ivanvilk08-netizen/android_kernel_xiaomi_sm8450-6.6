"""Apply after the 91 tests. Every transformation is pinned to source context."""
from pathlib import Path
def edit(path,*pairs):
    p=Path(path)
    s=p.read_text()
    for before,after in pairs:
        assert s.count(before)==1,(path,before,s.count(before))
        s=s.replace(before,after)
    p.write_text(s)

w='src/kernel/sched/walt/'
edit(w+'walt.h',('extern int input_boost_init(void);','extern void walt_set_input_vote(unsigned int type);\nextern int input_boost_init(void);'))
edit(w+'boost.c',
('static DEFINE_MUTEX(boost_mutex);','static DEFINE_MUTEX(boost_mutex);\nstatic unsigned int input_vote;'),
('if (sched_boosts[i].refcount >= 1)','if (i == input_vote || sched_boosts[i].refcount >= 1)'),
('if (prev_boost != NO_BOOST) {','input_vote = NO_BOOST;\n\tif (prev_boost != NO_BOOST) {'),
('int sched_set_boost(int type)\n{','''/* A contact owns one vote, independent of storage and system clients.
 * An explicit global reset still clears all votes under boost_mutex.
 */
void walt_set_input_vote(unsigned int type)
{
	int next;

	if (type >= SCHED_BOOST_END || unlikely(walt_disabled))
		type = NO_BOOST;
	mutex_lock(&boost_mutex);
	if (input_vote != type) {
		input_vote = type;
		next = sched_effective_boost();
		if (next != sched_boost_type) {
			sched_boosts[sched_boost_type].exit();
			sched_boosts[next].enter();
			sched_boost_type = next;
			sysctl_sched_boost = next;
			set_boost_policy(next);
			trace_sched_set_boost(next);
		}
	}
	mutex_unlock(&boost_mutex);
}

int sched_set_boost(int type)
{'''))
p=Path(w+'input-boost.c')
s=p.read_text()
a=s.index('\tif (sched_boost_active) {')
b=s.index('\n}',a)
s=s[:a]+'\tif (sched_boost_active) {\n\t\twalt_set_input_vote(0);\n\t\tsched_boost_active = false;\n\t}'+s[b:]
a=s.index('\tif (sched_boost_active) {',s.index('static void do_input_boost('))
b=s.index('\t/* Set the input_boost_min',a)
s=s[:a]+s[b:]
a=s.index('\tif (boost > 0) {')
b=s.index('\tduration = marble_budget_ms',a)
s=s[:a]+'''	if (boost || sched_boost_active) {
		walt_set_input_vote(boost);
		sched_boost_active = !!boost;
	}

'''+s[b:]
p.write_text(s.replace('unsigned int i, ret;\n\tstruct cpu_sync','unsigned int i;\n\tstruct cpu_sync').replace('unsigned int cpu, ret;\n\tunsigned int duration','unsigned int cpu;\n\tunsigned int duration'))
edit('src/drivers/cpufreq/qcom-cpufreq-hw.c',
('''"Error registering %s: %d\\n", data->irq_name, ret);
		return 0;''','''"Error registering %s: %d\\n", data->irq_name, ret);
		data->throttle_irq = -ENXIO;
		return 0;'''),
('bool cancel_throttle;', 'bool cancel_throttle;\n\tbool irq_polling;'),
('enable_irq(data->throttle_irq);\n\t\ttrace_dcvsh_throttle', 'data->irq_polling = false;\n\t\tenable_irq(data->throttle_irq);\n\t\ttrace_dcvsh_throttle'),
('''	/* Disable interrupt and enable polling */
	disable_irq_nosync(c_data->throttle_irq);''',
'''	/* Serialize the one IRQ disable with CPU offline and poll completion. */
	mutex_lock(&c_data->throttle_lock);
	if (c_data->cancel_throttle || c_data->irq_polling) {
		mutex_unlock(&c_data->throttle_lock);
		return IRQ_HANDLED;
	}
	c_data->irq_polling = true;
	disable_irq_nosync(c_data->throttle_irq);'''),
('schedule_delayed_work(&c_data->throttle_work, 0);','schedule_delayed_work(&c_data->throttle_work, 0);\n\tmutex_unlock(&c_data->throttle_lock);'),
('''	data->cancel_throttle = true;
	mutex_unlock(&data->throttle_lock);''',
'''	data->cancel_throttle = true;
	if (!data->irq_polling)
		disable_irq_nosync(data->throttle_irq);
	data->irq_polling = false;
	mutex_unlock(&data->throttle_lock);'''),
('irq_set_affinity_and_hint(data->throttle_irq, NULL);\n\tdisable_irq_nosync(data->throttle_irq);','irq_set_affinity_and_hint(data->throttle_irq, NULL);'))

ufs='src/drivers/ufs/host/ufs-qcom.'
edit(ufs+'h',('struct delayed_work fwork;', 'struct delayed_work fwork;\n\tbool monitor_enabled;'))
edit(ufs+'c',
('static inline void cancel_dwork_unvote_cpufreq', '''static DEFINE_SPINLOCK(ufs_monitor_lock);
static void ufs_qcom_toggle_pri_affinity(struct ufs_hba *hba, bool on);

/* Serialize the last enqueue with suspend. No idle timer after a quiet
 * window. The first request of a new window arms the existing work item.
 */
static void ufs_monitor_arm(struct ufs_qcom_host *host)
{
	unsigned long flags;

	spin_lock_irqsave(&ufs_monitor_lock, flags);
	if (host->monitor_enabled && !atomic_read(&host->therm_mitigation))
		queue_delayed_work(host->ufs_qos->workq, &host->fwork,
			msecs_to_jiffies(READ_ONCE(host->boost_monitor_timer)));
	spin_unlock_irqrestore(&ufs_monitor_lock, flags);
}

static void ufs_monitor_enable(struct ufs_qcom_host *host, bool enable)
{
	unsigned long flags;

	spin_lock_irqsave(&ufs_monitor_lock, flags);
	host->monitor_enabled = enable;
	spin_unlock_irqrestore(&ufs_monitor_lock, flags);
	if (enable && atomic_read(&host->num_reqs_threshold))
		ufs_monitor_arm(host);
}

static inline void cancel_dwork_unvote_cpufreq'''),
('''	cancel_delayed_work_sync(&host->fwork);
#if IS_ENABLED(CONFIG_SCHED_WALT)
	if (host->esi_mask.bits[0] && host->enforce_high_irq_cpus)
		walt_unset_enforce_high_irq_cpus(&host->esi_mask);
	sched_set_boost(STORAGE_BOOST_DISABLE);
#endif''',
'''	ufs_monitor_enable(host, false);
	cancel_delayed_work_sync(&host->fwork);
	if (host->irq_affinity_support && atomic_read(&host->hi_pri_en))
		ufs_qcom_toggle_pri_affinity(hba, false);'''),
('''	queue_delayed_work(host->ufs_qos->workq, &host->fwork,
			   msecs_to_jiffies(READ_ONCE(host->boost_monitor_timer)));''',
'''	if (host->cur_freq_vote || atomic_read(&host->num_reqs_threshold))
		ufs_monitor_arm(host);'''),
('''			if (!host->cpufreq_dis && !atomic_read(&host->therm_mitigation)) {
				queue_delayed_work(host->ufs_qos->workq, &host->fwork,
				msecs_to_jiffies(READ_ONCE(host->boost_monitor_timer)));
			}''',
'''			if (!host->cpufreq_dis)
				ufs_monitor_enable(host, true);'''),
('''	if (qcg->perf_core && !host->cpufreq_dis)
		atomic_inc(&host->num_reqs_threshold);''',
'''	if (qcg->perf_core && !host->cpufreq_dis &&
	    !atomic_read(&host->therm_mitigation) &&
	    atomic_inc_return(&host->num_reqs_threshold) == 1)
		ufs_monitor_arm(host);'''),
('''		atomic_set(&host->therm_mitigation, 0);''',
'''		atomic_set(&host->therm_mitigation, 0);
		if (!host->cpufreq_dis && atomic_read(&host->clks_on))
			ufs_monitor_enable(host, true);'''),
('''		cancel_dwork_unvote_cpufreq(hba);
		if (host->irq_affinity_support)
			ufs_qcom_toggle_pri_affinity(hba, false);''','''		cancel_dwork_unvote_cpufreq(hba);'''),
('''		ufs_qcom_cfg_timers(hba,
				    dev_req_params->gear_rx,''',
'''		if (scale_up && !host->cpufreq_dis)
			ufs_monitor_enable(host, true);
		ufs_qcom_cfg_timers(hba,
				    dev_req_params->gear_rx,'''),
('if (on && atomic_read(&host->therm_mitigation))','if (on == !!atomic_read(&host->hi_pri_en) ||\n\t    (on && atomic_read(&host->therm_mitigation)))'))

m='modules/qcom/opensource/'
edit(m+'display-drivers/msm/dsi/dsi_panel_mi.c',
('''		if (*bl_lvl)
			dsi_panel_mi_set_doze(panel, true);''',
'''		if (*bl_lvl && !marble_skip_capped_backlight(panel))
			dsi_panel_mi_set_doze(panel, true);'''),
('''/*
 * Returns true if the backlight level''','''static bool dsi_panel_mi_aod_als_active(struct dsi_panel *panel);

static bool marble_skip_capped_backlight(struct dsi_panel *panel)
{
	struct dsi_panel_mi *mi = &panel->mi;

	/* last_bl_lvl has already been saved for when the thermal cap lifts. */
	return mi->aod_als_ceiling && mi->aod_als_ceiling <= mi->doze_lbm_dbv &&
		mi->aod_als_dbv == mi->aod_als_ceiling &&
		mi->doze_active == DSI_PANEL_MI_DOZE_LBM &&
		!mi->doze_fallback_active && dsi_panel_mi_aod_als_active(panel) &&
		panel->panel_of_node &&
		of_property_read_bool(panel->panel_of_node, "mi,doze-cache-backlight");
}

/*
 * Returns true if the backlight level'''),
('if (cmd->msg.tx_len < len + 1 || payload[0] != reg)', 'if (!payload || cmd->msg.tx_len <= len || payload[0] != reg)'),
('offset + len > sizeof(mi->vdc_param)', 'len > sizeof(mi->vdc_param) - offset'),
('if (set->cmds[index].msg.tx_len < len + 1 || payload[0] != reg)', 'if (!payload || set->cmds[index].msg.tx_len <= len || payload[0] != reg)'),
('if (mi->gamma_pending)\n\t\tdsi_panel_mi_update_gamma(panel);',
 '''if (mi->gamma_pending && *bl_lvl && !atomic_read(&panel->esd_recovery_pending))
		dsi_panel_mi_update_gamma(panel);'''))
edit(m+'audio-kernel/asoc/msm_common.c',
('''	qos_vote_status = ucontrol->value.enumerated.item[0];
	if (qos_vote_status) {''',
'''	if (ucontrol->value.enumerated.item[0] > 1) {
		mutex_unlock(&msm_audio_qos_lock);
		return -EINVAL;
	}
	if (ucontrol->value.enumerated.item[0]) {
		if (qos_client_active_cnt == UINT_MAX) {
			mutex_unlock(&msm_audio_qos_lock);
			return -EOVERFLOW;
		}'''),
('''			msm_audio_update_qos_request(PM_QOS_CPU_LATENCY_DEFAULT_VALUE);
	}
	mutex_unlock''',
'''			msm_audio_update_qos_request(PM_QOS_CPU_LATENCY_DEFAULT_VALUE);
	}
	qos_vote_status = !!qos_client_active_cnt;
	mutex_unlock'''))
edit('src/drivers/devfreq/governor_msm_adreno_tz.c',
('''		busy_time *= scale;
		do_div(busy_time, 100);''',
'''		busy_time *= scale;
		do_div(busy_time, 100);
		if (!busy_time)
			busy_time = 1;'''))

p=Path('src/drivers/usb/typec/ucsi/ucsi_qti_glink.c')
s=p.read_text()
a=s.index('static int handle_ucsi_read_ack(')
b=s.index('static int handle_ucsi_notify(',a)
t=s[a:b].replace('atomic_set(&udev->rx_valid, 0);\n','')
t=t.replace('\t\t\t\treturn -EINVAL;', '\t\treturn -EINVAL;')
x=t.index('static int handle_ucsi_write_ack(')
t=t[:x].replace('return -EINVAL;', 'atomic_set(&udev->rx_valid, 0);\n\t\tcomplete(&udev->read_ack);\n\t\treturn -EINVAL;')+t[x:].replace('return -EINVAL;', 'WRITE_ONCE(udev->write_status, -EIO);\n\t\tcomplete(&udev->write_ack);\n\t\treturn -EINVAL;').replace('pr_debug("write ack','WRITE_ONCE(udev->write_status, 0);\n\tpr_debug("write ack')
s=s[:a]+t+s[b:]
s=s.replace('bool stopping;', 'bool stopping;\n\tint write_status;')
a=s.index('static int ucsi_qti_glink_write(')
b=s.index('static const struct ucsi_operations',a)
t=s[a:b]
assert t.count('PMIC_GLINK_STATE_DOWN)\n\t\treturn 0;')==2
t=t.replace('PMIC_GLINK_STATE_DOWN)\n\t\treturn 0;', 'PMIC_GLINK_STATE_DOWN)\n\t\treturn -ENOTCONN;')
t=t.replace('reinit_completion(&udev->read_ack);','atomic_set(&udev->rx_valid, 0);\n\treinit_completion(&udev->read_ack);')
t=t.replace('reinit_completion(&udev->write_ack);','WRITE_ONCE(udev->write_status, -EIO);\n\treinit_completion(&udev->write_ack);')
t=t.replace('set_bit(CMD_PENDING, &udev->flags);\n\t\treinit_completion(&udev->sync_write_ack);','reinit_completion(&udev->sync_write_ack);\n\t\tset_bit(CMD_PENDING, &udev->flags);')
t=t.replace('if (sync) {\n\t\trc = wait_for_completion_timeout', 'rc = READ_ONCE(udev->write_status);\n\tif (rc)\n\t\tgoto out;\n\n\tif (sync) {\n\t\trc = wait_for_completion_timeout')
t=t.replace('if (((u8 *)val)[0] == UCSI_GET_CONNECTOR_STATUS)', 'if (offset == UCSI_CONTROL && val_len && ((const u8 *)val)[0] == UCSI_GET_CONNECTOR_STATUS)')
assert 'rc = READ_ONCE(udev->write_status);' in t
p.write_text(s[:a]+t+s[b:])

edit(m+'video-driver/driver/vidc/src/msm_vidc_power.c',
('''	inst->power.ddr_bw = vote_data->calc_bw_ddr;
	inst->power.sys_cache_bw = vote_data->calc_bw_llcc;

set_buses:
	inst->power.power_mode = vote_data->power_mode;''',
'''set_buses:
	/* Publish mode and both bandwidth estimates as one snapshot for
	 * other sessions walking core->instances under core->lock.
	 */
	mutex_lock(&core->lock);
	if (vote_data->power_mode != VIDC_POWER_TURBO) {
		inst->power.ddr_bw = vote_data->calc_bw_ddr;
		inst->power.sys_cache_bw = vote_data->calc_bw_llcc;
	}
	inst->power.power_mode = vote_data->power_mode;
	mutex_unlock(&core->lock);'''),
('''	if (i < 0)
		i = 0;
	if (increment)''','''	if (i < 0) {
		/* Even the highest clock cannot satisfy the aggregate load. */
		i = 0;
		decrement = false;
	}
	if (increment)'''))
