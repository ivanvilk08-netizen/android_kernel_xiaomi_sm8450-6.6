"""List resource acquisition sites and counterparts for review, not a leak detector."""
from pathlib import Path
import re,json,collections
groups={
 'network':r'/(?:wlan|cnss|bluetooth|btfm|ipa/|rmnet|qrtr)',
 'camera':r'/(?:camera|cam_|cam-)',
 'audio':r'/(?:audio|asoc|soundwire|lpass)',
 'charging':r'/(?:power/supply|usb/typec)',
 'gpu':r'/(?:graphics-kernel|gpu/msm|devfreq/governor_msm_adreno)',
 'display_touch':r'/(?:display-drivers|input/touchscreen)',
 'video':r'/(?:video-driver|media/platform/qcom)',
 'storage':r'/(?:ufs/|block/zram|f2fs/)',
 'sleep':r'/(?:soc/qcom|cpuidle|power/domain|interconnect/qcom|kernel/power)'}
pairs={
 'runtime':('pm_runtime_get_sync pm_runtime_resume_and_get pm_runtime_get_noresume','pm_runtime_put pm_runtime_put_sync pm_runtime_put_autosuspend pm_runtime_put_noidle pm_runtime_put_sync_suspend'),
 'wake':('pm_stay_awake __pm_stay_awake','pm_relax __pm_relax'),
 'qos':('freq_qos_add_request cpu_latency_qos_add_request dev_pm_qos_add_request','freq_qos_remove_request cpu_latency_qos_remove_request dev_pm_qos_remove_request'),
 'work':('schedule_delayed_work queue_delayed_work mod_delayed_work','cancel_delayed_work cancel_delayed_work_sync flush_delayed_work disable_delayed_work_sync'),
 'clock':('clk_prepare_enable','clk_disable_unprepare')}
apis={a:(kind,i) for kind,pair in pairs.items() for i,names in enumerate(pair) for a in names.split()}
pattern=re.compile(r'\b('+'|'.join(apis)+r')\s*\(')
def inspect(src):
    rows={}
    for n,line in enumerate(src.splitlines(),1):
        for m in pattern.finditer(line):
            kind,i=apis[m[1]]
            rows.setdefault(kind,[[],[]])[i].append((n,m[1]))
    return rows
if __name__=='__main__':
    assert inspect('pm_stay_awake(dev);\npm_relax(dev);')['wake']==[[(1,'pm_stay_awake')],[(2,'pm_relax')]]
    result={k:{} for k in groups}
    rules={k:re.compile(v) for k,v in groups.items()}
    for root in ['src/drivers','src/kernel/power','src/fs/f2fs','src/sound','modules/qcom/opensource']:
        for p in sorted(Path(root).rglob('*.c')):
            if p.is_symlink(): continue
            tags=[k for k,r in rules.items() if r.search(str(p))]
            if not tags: continue
            rows=inspect(p.read_text(errors='replace'))
            if rows:
                for k in tags: result[k][str(p)]=rows
    for k,files in result.items():
        print('Resource review',k,len(files),'files',sum(bool(a and not b) for r in files.values() for a,b in r.values()),'groups with no local counterpart')
    Path('diagnostics/resource-sites.json').write_text(json.dumps(result,indent=1))
