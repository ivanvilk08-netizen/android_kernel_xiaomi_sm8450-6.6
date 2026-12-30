from observe103 import report,capture
from unittest.mock import patch
import subprocess
def fake(cmd,**kw):
    run(['sh','-n'],input=kw['input'],check=True)
    return subprocess.CompletedProcess(cmd,0,b'kernel k\nboot abc\nram_kb 8000000\nuptime 5\nlast.last_failed_dev 0000:01:00.0\ncount.suspend.fail 7\ncount.tis.policy7.900 2\ncount.tis.policy7.1800 3\nend 1\n')
run=subprocess.run
with patch('observe103.subprocess.run',side_effect=fake):
    a=capture()
b=dict(a,uptime=15)
assert 'last_failure_snapshot' not in report(a,b)['suspend']
b.update({'count.suspend.fail':8,'count.tis.policy7.900':5,'count.tis.policy7.1800':4})
r=report(a,b)
assert r['suspend']['last_failure_snapshot']['last_failed_dev']=='0000:01:00.0'
assert r['cpu_frequency_share_percent']['policy7']=={'900':75,'1800':25}
for v in [None,0]:
    c=b.copy()
    if v is None:del c['count.tis.policy7.900']
    else:c['count.tis.policy7.900']=v
    assert report(a,c)['cpu_frequency_share_percent']=={}
print('Suspend history and partial CPU counters passed')
