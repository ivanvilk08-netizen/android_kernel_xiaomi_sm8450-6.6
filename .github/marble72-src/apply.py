from pathlib import Path
import sys
root=Path(sys.argv[1])
def change(path,old,new):
 p=root/path
 s=p.read_text()
 if s.count(old)==0 and s.count(new)==1:
  print("Already applied",path)
  return
 if s.count(old)!=1: raise RuntimeError(f"Unknown input: {path} {old[:55]}")
 p.write_text(s.replace(old,new))
d="modules/qcom/opensource/display-drivers/msm/"
change(d+"dsi/dsi_panel_mi.c",'''		mi->bl_sync = !mi->bl_sync;
		dsi_panel_tx_cmd_set(panel, mi->bl_sync ?
				DSI_CMD_SET_MI_BL_SYNC_ON :
				DSI_CMD_SET_MI_BL_SYNC_OFF);''','''		bool sync = *bl_lvl > mi->bl_sync_threshold;

		/* Do not cache a failed transition. Retry on the next update. */
		if (!dsi_panel_tx_cmd_set(panel, sync ?
				DSI_CMD_SET_MI_BL_SYNC_ON :
				DSI_CMD_SET_MI_BL_SYNC_OFF))
			mi->bl_sync = sync;''')
change(d+"sde/sde_connector.c",'''	if (!c_conn->allow_bl_update) {
		c_conn->unset_bl_level = bl_config->bl_level;
		return 0;
	}

	if (c_conn->unset_bl_level)
		bl_config->bl_level = c_conn->unset_bl_level;''','''	/* A scale-only event must not replace pending panel brightness
	 * with the previous frame. Recompute from the effective UI value
	 * when writes are deferred, including an explicit zero.
	 */
	if (!c_conn->allow_bl_update) {
		u32 max_ui = bl_config->brightness_max_level;
		u32 ui = min_t(u32, READ_ONCE(bl_config->brightness), max_ui);

		if (!max_ui)
			return -EINVAL;
		c_conn->unset_bl_level = mult_frac(ui, bl_config->bl_max_level, max_ui);
		if (ui && !c_conn->unset_bl_level)
			c_conn->unset_bl_level = 1;
		return 0;
	}

	if (c_conn->unset_bl_level)
		bl_config->bl_level = c_conn->unset_bl_level;

	/* Thermal limits can fall while waiting for the first frame. */
	if (bl_config->brightness_max_level)
		bl_config->bl_level = min_t(u32, bl_config->bl_level,
				sde_marble_aod_dbv_ceiling(c_conn, bl_config));''')
change("src/kernel/sched/walt/input-boost.c",'''	int enabled = 0;

	for_each_possible_cpu(cpu) {''','''	int enabled = 0;

	/* Synchronisation, scan metadata and contact releases alone are
	 * not new input. Keep motion, press, repeat and multitouch starts.
	 */
	if (type == EV_SYN || type == EV_MSC ||
	    (type == EV_KEY && !value) ||
	    (type == EV_ABS && code == ABS_MT_TRACKING_ID && value < 0))
		return;

	for_each_possible_cpu(cpu) {''')
change("src/drivers/devfreq/governor_msm_adreno_tz.c",'''	if (stats->total_time && !priv->bin.busy_time &&
	    priv->bin.total_time >= marble_idle_us()) {''','''	/* A sub-MIN_BUSY burst can otherwise linger in the bin forever.
	 * Require a new, truly idle sample and less than 1% accumulated
	 * activity before aging out residual work. Never skip a TZ decision.
	 */
	if (stats->total_time && !stats->busy_time &&
	    priv->bin.total_time >= marble_idle_us() &&
	    (!priv->bin.busy_time ||
	     (stats->total_time >= FLOOR && priv->bin.busy_time < MIN_BUSY &&
	      (u64)priv->bin.busy_time * 100 < priv->bin.total_time))) {
		priv->bin.busy_time = 0;''')
z="src/drivers/block/zram/zram_drv.c"
change(z,'''		pr_err("Compression failed! err=%d\\n", ret);
		zs_free(zram->mem_pool, handle);''','''		pr_err("Compression failed! err=%d\\n", ret);
		/* Only the slow-path retry already owns an allocation. */
		if (!IS_ERR_VALUE(handle))
			zs_free(zram->mem_pool, handle);''')
change(z,'''		zram_slot_unlock(zram, index);

		ret = read_from_bdev(zram, page, zram_get_element(zram, index),
				     parent);''','''		unsigned long backing = zram_get_element(zram, index);

		zram_slot_unlock(zram, index);
		ret = read_from_bdev(zram, page, backing, parent);''')
gc=root/"src/fs/f2fs/gc.c"
s=gc.read_text().split("wait_event_freezable_timeout(*wq,",1)[1].split("if (sbi->sb->s_writers.frozen",1)[0]
if s.index("if (f2fs_readonly") < s.index("if (kthread_should_stop())"):
 change("src/fs/f2fs/gc.c",'''		if (f2fs_readonly(sbi->sb)) {
			stat_other_skip_bggc_count(sbi);
			continue;
		}
		if (kthread_should_stop())
			break;''','''		/* A read-only remount cannot prevent GC thread shutdown. */
		if (kthread_should_stop())
			break;
		if (f2fs_readonly(sbi->sb)) {
			stat_other_skip_bggc_count(sbi);
			continue;
		}''')
change("modules/qcom/opensource/wlan/qcacld-3.0/core/hdd/src/wlan_hdd_power.c",'''	wlan_hdd_print_suspend_fail_stats(hdd_ctx);
	hdd_ctx->suspend_resume_stats.suspend_fail[reason]++;''','''	hdd_ctx->suspend_resume_stats.suspend_fail[reason]++;''')
