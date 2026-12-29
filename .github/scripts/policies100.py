"""Report effective options. Missing symbols are distinct from disabled ones."""
import json
import sys
from pathlib import Path

GROUPS = {
    "scheduler": "SCHED_WALT SCHED_CLASS_EXT ENERGY_MODEL UCLAMP_TASK UCLAMP_TASK_GROUP CPU_FREQ CPU_IDLE HOTPLUG_CPU PREEMPT PREEMPT_DYNAMIC PREEMPT_RT IRQ_TIME_ACCOUNTING RCU_NOCB_CPU NO_HZ_IDLE HIGH_RES_TIMERS GENERIC_CLOCKEVENTS_BROADCAST WQ_POWER_EFFICIENT_DEFAULT HZ ANDROID_BINDER_IPC",
    "frame": "DRM SYNC_FILE DMA_SHARED_BUFFER DMABUF_HEAPS QCOM_KGSL DEVFREQ_GOV_QCOM_ADRENO_TZ QCOM_GMU QCOM_LLCC",
    "memory": "LRU_GEN LRU_GEN_ENABLED ZRAM ZSMALLOC SLUB COMPACTION ZRAM_MULTI_COMP ZRAM_TRACK_ENTRY_ACTIME ZRAM_WRITEBACK ZRAM_MEMORY_TRACKING ZSWAP CMA DAMON DAMON_SYSFS KSM TRANSPARENT_HUGEPAGE PSI PSI_DEFAULT_DISABLED MEMCG",
    "sleep": "PM_SLEEP PM_AUTOSLEEP SUSPEND SUSPEND_FREEZER QCOM_RPMH QCOM_RPMHPD QCOM_AOSS_QMP ARM_PSCI_FW INTERCONNECT PM_GENERIC_DOMAINS REGULATOR COMMON_CLK THERMAL",
    "io": "SCSI_UFSHCD SCSI_UFS_QCOM F2FS_FS F2FS_FS_COMPRESSION EROFS_FS EROFS_FS_ZIP_LZMA EROFS_FS_ZIP_DEFLATE FS_ENCRYPTION SCSI_UFS_HPB BLK_CGROUP BLK_DEV_THROTTLING",
    "drivers": "WLAN BT BT_QCA BT_HCIUART RMNET QCOM_IPA USB_OTG USB_ROLE_SWITCH USB_DWC3_DUAL_ROLE TYPEC VIDEO_DEV SND_SOC POWER_SUPPLY INPUT_TOUCHSCREEN",
    "debug": "KFENCE KASAN KCSAN UBSAN LOCKDEP PROVE_LOCKING KUNIT FTRACE TRACING SCHEDSTATS PSTORE PSTORE_RAM PSTORE_CONSOLE",
    "build": "CC_VERSION_TEXT LTO_CLANG_THIN CFI_CLANG MODVERSIONS MODULE_SIG MODULE_SIG_FORCE IKCONFIG KSU KPM KSU_SUSFS",
}

def audit(lines, variant):
    if variant not in ("nova", "rootless"):
        raise ValueError(variant)
    config = {}
    for line in lines:
        if line.startswith("# CONFIG_") and line.endswith(" is not set"):
            key, value = line.split()[1], "n"
        elif line.startswith("CONFIG_") and "=" in line:
            key, value = line.split("=", 1)
        else:
            continue
        if key in config:
            raise ValueError(key)
        config[key] = value
    report = {group: {k: config.get("CONFIG_" + k) for k in keys.split()}
              for group, keys in GROUPS.items()}
    for key in "IKCONFIG MODVERSIONS PSTORE PSTORE_RAM PSTORE_CONSOLE USB_OTG USB_ROLE_SWITCH USB_DWC3_DUAL_ROLE".split():
        if config.get("CONFIG_" + key) != "y":
            raise ValueError(key)
    for key in ("CONFIG_KSU", "CONFIG_KPM", "CONFIG_KSU_SUSFS"):
        if config.get(key, "n") != ("y" if variant == "nova" else "n"):
            raise ValueError(key)
    return {"variant": variant, "effective": report}

if __name__ == "__main__":
    print(json.dumps(audit(Path(sys.argv[1]).read_text().splitlines(), sys.argv[2]), indent=2))
