"""Apply selected Evolution-X-Devices changes to the AMD build, then adapt locally."""
from pathlib import Path
import re, subprocess

patches=Path(__file__).with_name('backports100.patch').read_text()
chunks=re.split(r'(?m)^From (?=[a-f0-9]{40}\n)',patches)[1:]
assert len(chunks)==10
for patch in chunks:
    root='modules' if '\n--- a/qcom/' in patch else 'src'
    cmd=['git','-C',root,'apply','--whitespace=error-all']
    data=('From '+patch).encode()
    check=subprocess.run(cmd+['--check'],input=data,stderr=subprocess.PIPE)
    if check.returncode:
        if subprocess.run(cmd+['--reverse','--check'],input=data).returncode:
            raise RuntimeError(check.stderr.decode())
        print(root,'present',patch[:40])
    else:
        subprocess.run(cmd,input=data,check=True)
        print(root,'applied',patch[:40])

def change(path,*pairs):
    p=Path(path)
    s=p.read_text()
    for a,b in pairs:
        assert s.count(a)==1,(path,a,s.count(a))
        s=s.replace(a,b)
    p.write_text(s)

# Claim requests before draining. An enqueue of the same CPU during a drain
# belongs to the next pass. Check stop again after publishing the sleep state.
change('src/kernel/sched/walt/walt_halt.c',
 ('\t\t\tschedule();\n\t\t\tset_current_state(TASK_RUNNING);',
  '\t\t\tif (!kthread_should_stop())\n\t\t\t\tschedule();\n\t\t\t__set_current_state(TASK_RUNNING);'),
 ('\t\tcpumask_copy(&local_cpus, cpus_ptr);',
  '\t\tcpumask_copy(&local_cpus, cpus_ptr);\n\t\tcpumask_clear(cpus_ptr);'),
 ('''
		raw_spin_lock_irqsave(&walt_drain_pending_lock, flags);
		cpumask_andnot(cpus_ptr, cpus_ptr, &local_cpus);
		raw_spin_unlock_irqrestore(&walt_drain_pending_lock, flags);
''',''))
# Preserve the original freezer behaviour for hibernation builds.
change('src/kernel/power/process.c', ('\tpm_freezing = true;',
 '\tif (IS_ENABLED(CONFIG_HIBERNATION))\n\t\tpm_wakeup_clear(0);\n\tpm_freezing = true;'))
change('src/kernel/power/suspend.c', ('\tpm_wakeup_clear(0);\n\tif (state == PM_SUSPEND_TO_IDLE)',
 '\tif (!IS_ENABLED(CONFIG_HIBERNATION))\n\t\tpm_wakeup_clear(0);\n\tif (state == PM_SUSPEND_TO_IDLE)'))

m='modules/qcom/opensource/'
change(m+'display-drivers/msm/dsi/dsi_panel_mi.c',
 ('''	else if (track_dbv)
		mi->aod_als_dbv = 0;''','''	else if (track_dbv) {
		/* 0 means native, 1..LBM means capped. Reserve an invalid
		 * value until a successful transfer confirms panel state.
		 */
		mi->aod_als_dbv = panel->panel_of_node &&
			of_property_read_bool(panel->panel_of_node, "mi,doze-retry-dcs") &&
			dsi_panel_mi_aod_als_supported(panel) ? U16_MAX : 0;
	}'''),
 ('\tbool leave_doze = mi->doze && !doze;', '''	bool leave_doze = mi->doze && !doze;
	bool old_doze = mi->doze;
	u32 request = mi->doze_request;
	int rc;'''),
 ('\treturn dsi_panel_mi_apply_doze(panel,\n\t\t\tdoze ?', '\trc = dsi_panel_mi_apply_doze(panel,\n\t\t\tdoze ?'),
 ('fallback(panel), leave_doze);','''fallback(panel), leave_doze);
	if (rc && mi->aod_als_dbv == U16_MAX) {
		mi->doze = old_doze;
		mi->doze_request = request;
	}
	return rc;'''))
change(m+'audio-kernel/asoc/codecs/lpass-cdc/lpass-cdc-va-macro.c',
 ('''		pm_runtime_get_sync(va_priv->dev);
		if (lpass_cdc_check_core_votes(va_priv->dev)) {
			rc = 0;
		} else {
			rc = -ENOTSYNC;
		}
	} else {
		pm_runtime_put_autosuspend(va_priv->dev);
		pm_runtime_mark_last_busy(va_priv->dev);
	}''',
 '''		rc = pm_runtime_resume_and_get(va_priv->dev);
		if (rc < 0)
			return rc;
		if (lpass_cdc_check_core_votes(va_priv->dev))
			return 0;
		rc = -ENOTSYNC;
	}
	pm_runtime_mark_last_busy(va_priv->dev);
	pm_runtime_put_autosuspend(va_priv->dev);'''),
 ('''				if (va_priv->dev_up)
					break;
				vote_err = true;''','''				if (va_priv->dev_up) {
					lpass_cdc_clk_rsc_request_clock(va_priv->dev,
						va_priv->default_clk_id,
						TX_CORE_CLK, false);
					break;
				}
				vote_err = true;'''))
# Drain exactly the old batch. Status processing also calls handlers unlocked.
change(m+'wlan/qca-wifi-host-cmn/dp/wifi3.0/dp_reo.c',
 ('''	union hal_reo_status reo_status;

	reo_status.queue_status.header.status =''','''	union hal_reo_status reo_status = { 0 };
	typeof(soc->rx.reo_cmd_list) pending;

	TAILQ_INIT(&pending);
	reo_status.queue_status.header.status ='''),
 ('''		reo_cmd->handler(soc, reo_cmd->data, &reo_status);
		qdf_mem_free(reo_cmd);
	}
	qdf_spin_unlock_bh(&soc->rx.reo_cmd_lock);''','''		TAILQ_INSERT_TAIL(&pending, reo_cmd, reo_cmd_list_elem);
	}
	qdf_spin_unlock_bh(&soc->rx.reo_cmd_lock);

	TAILQ_FOREACH_SAFE(reo_cmd, &pending, reo_cmd_list_elem, tmp_cmd) {
		TAILQ_REMOVE(&pending, reo_cmd, reo_cmd_list_elem);
		reo_cmd->handler(soc, reo_cmd->data, &reo_status);
		qdf_mem_free(reo_cmd);
	}'''))
