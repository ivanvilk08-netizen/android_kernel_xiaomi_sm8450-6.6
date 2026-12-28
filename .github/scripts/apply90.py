"""Apply after vendor90.patch on the 89 baseline. Fail closed on drift."""
from pathlib import Path
def edit(path, pairs):
    p = Path(path)
    s = p.read_text()
    for before, after in pairs:
        if s.count(before) != 1:
            raise ValueError((path, before))
        s = s.replace(before, after)
    p.write_text(s)

edit('src/kernel/sched/walt/input-boost.c', [
('marble_input_us(void)', 'marble_input_us(unsigned int type, unsigned int code, int value)'),
('return intervals[id < ARRAY_SIZE(intervals) ? id : 1];',
'''/* Accept a distinct finger down after 100 ms in balanced mode.
	 * Motion, key repeats and release events never get this exception.
	 */
	if (id == 1 && ((type == EV_ABS && code == ABS_MT_TRACKING_ID &&
			 value >= 0) || (type == EV_KEY && code == BTN_TOUCH && value == 1)))
		return 100000;
	return intervals[id < ARRAY_SIZE(intervals) ? id : 1];'''),
('now - last < marble_input_us()', 'now - last < marble_input_us(type, code, value)')])
edit('src/drivers/devfreq/governor_msm_adreno_tz.c', [
('One 120 Hz frame earlier only for completely idle bins.',
 'Release one level after four idle frames at 120 Hz in balanced mode.'),
('return id ? 41667 : 25000;', 'return id ? 33334 : 25000;')])
edit('src/drivers/block/zram/zram_drv.c', [
('if (val != page[last_pos])',
 '''/* Reject pages with equal padding but different payload before scanning. */
	if (val != page[last_pos] || val != page[(last_pos + 1) / 2])''')])

audio = 'modules/qcom/opensource/audio-kernel/asoc/'
tx = audio + 'codecs/lpass-cdc/lpass-cdc-tx-macro.c'
# Keep work lifetime separate from the per-device volume lock.
edit(tx, [
('struct lpass_cdc_tx_macro_priv *g_lpass_cdc_tx_priv;',
 '''static DEFINE_MUTEX(tx_hs_lifetime_lock);
struct lpass_cdc_tx_macro_priv *g_lpass_cdc_tx_priv;'''),
('void lpass_cdc_tx_macro_mute_hs(void)\n{','static void tx_mute_hs_locked(void)\n{'),
('EXPORT_SYMBOL(lpass_cdc_tx_macro_mute_hs);',
'''void lpass_cdc_tx_macro_mute_hs(void)
{
	mutex_lock(&tx_hs_lifetime_lock);
	tx_mute_hs_locked();
	mutex_unlock(&tx_hs_lifetime_lock);
}
EXPORT_SYMBOL(lpass_cdc_tx_macro_mute_hs);'''),
('\tg_lpass_cdc_tx_priv = tx_priv;\n',''),
('''	INIT_DELAYED_WORK(&tx_priv->tx_hs_unmute_dwork,
			  tx_macro_hs_unmute_dwork);
	tx_priv->component = component;''',
'''	mutex_lock(&tx_hs_lifetime_lock);
	tx_priv->component = component;
	g_lpass_cdc_tx_priv = tx_priv;
	mutex_unlock(&tx_hs_lifetime_lock);'''),
('mutex_init(&tx_priv->hs_mute_lock);',
'''mutex_init(&tx_priv->hs_mute_lock);
	INIT_DELAYED_WORK(&tx_priv->tx_hs_unmute_dwork, tx_macro_hs_unmute_dwork);'''),
('static int lpass_cdc_tx_macro_deinit(struct snd_soc_component *component)\n{',
'''static void tx_hs_detach(struct lpass_cdc_tx_macro_priv *tx_priv)
{
	mutex_lock(&tx_hs_lifetime_lock);
	if (g_lpass_cdc_tx_priv == tx_priv)
		g_lpass_cdc_tx_priv = NULL;
	cancel_delayed_work_sync(&tx_priv->tx_hs_unmute_dwork);
	tx_priv->hs_muted = false;
	tx_priv->component = NULL;
	mutex_unlock(&tx_hs_lifetime_lock);
}

static int lpass_cdc_tx_macro_deinit(struct snd_soc_component *component)
{'''),
('tx_priv->component = NULL;\n\treturn 0;', 'tx_hs_detach(tx_priv);\n\treturn 0;'),
('err_reg_macro:\n\tmutex_destroy(&tx_priv->mclk_lock);',
 'err_reg_macro:\n\ttx_hs_detach(tx_priv);\n\tmutex_destroy(&tx_priv->mclk_lock);'),
('''	if (g_lpass_cdc_tx_priv == tx_priv)
		g_lpass_cdc_tx_priv = NULL;
	cancel_delayed_work_sync(&tx_priv->tx_hs_unmute_dwork);
	pm_runtime_disable''', '''	tx_hs_detach(tx_priv);
	pm_runtime_disable''')])

common = audio + 'msm_common.c'
s = Path(common).read_text()
def function(name):
    i = s.index('static void msm_audio_' + name + '_qos_request(')
    return s[i:s.index('\n}', i)+2]
edit(common, [
('#define MAX_CPU_CLUSTER 3 /*Silver, Gold, Prime*/\n',''),
('static int cluster_first_cpu[MAX_CPU_CLUSTER] = {-1, };','static DEFINE_MUTEX(msm_audio_qos_lock);'),
('static struct dev_pm_qos_request *msm_audio_req = NULL;',
 'static struct dev_pm_qos_request msm_audio_req[NR_CPUS];'),
(function('add'),'''static void msm_audio_add_qos_request(void)
{
	int cpu, ret, added = 0;
	const struct cpumask *silver = topology_core_cpumask(cpumask_first(cpu_possible_mask));

	mutex_lock(&msm_audio_qos_lock);
	for_each_cpu(cpu, silver) {
		struct device *dev = get_cpu_device(cpu);

		if (!dev)
			continue;
		if (!dev_pm_qos_request_active(&msm_audio_req[cpu])) {
			ret = dev_pm_qos_add_request(dev, &msm_audio_req[cpu],
					DEV_PM_QOS_RESUME_LATENCY,
					PM_QOS_CPU_LATENCY_DEFAULT_VALUE);
			if (ret < 0)
				continue;
		}
		if (++added == 2)
			break;
	}
	mutex_unlock(&msm_audio_qos_lock);
}'''),
(function('remove'),'''static void msm_audio_remove_qos_request(void)
{
	int cpu;

	mutex_lock(&msm_audio_qos_lock);
	for_each_possible_cpu(cpu)
		if (dev_pm_qos_request_active(&msm_audio_req[cpu]))
			dev_pm_qos_remove_request(&msm_audio_req[cpu]);
	qos_client_active_cnt = 0;
	qos_vote_status = 0;
	mutex_unlock(&msm_audio_qos_lock);
}'''),
(function('update'),'''static void msm_audio_update_qos_request(u32 latency)
{
	int cpu;

	for_each_possible_cpu(cpu)
		if (dev_pm_qos_request_active(&msm_audio_req[cpu]) &&
		    dev_pm_qos_update_request(&msm_audio_req[cpu], latency) < 0)
			pr_err_ratelimited("audio latency update failed for cpu%d\\n", cpu);
}'''),
('qos_vote_status = ucontrol->value.enumerated.item[0];',
 'mutex_lock(&msm_audio_qos_lock);\n\tqos_vote_status = ucontrol->value.enumerated.item[0];'),
('''		if (qos_client_active_cnt > 0)
			qos_client_active_cnt--;
		if (qos_client_active_cnt == 0)
			msm_audio_update_qos_request(PM_QOS_CPU_LATENCY_DEFAULT_VALUE);
	}''','''		if (qos_client_active_cnt && !--qos_client_active_cnt)
			msm_audio_update_qos_request(PM_QOS_CPU_LATENCY_DEFAULT_VALUE);
	}
	mutex_unlock(&msm_audio_qos_lock);'''),
('ucontrol->value.enumerated.item[0] = qos_vote_status;',
 'mutex_lock(&msm_audio_qos_lock);\n\tucontrol->value.enumerated.item[0] = qos_vote_status;\n\tmutex_unlock(&msm_audio_qos_lock);')])
