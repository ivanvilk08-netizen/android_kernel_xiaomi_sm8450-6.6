"""Last source edits. Fail closed if a preceding overlay changed the contract."""
from pathlib import Path
import tempfile
import subprocess

def replace(source, old, new):
    if source.count(old) != 1:
        raise ValueError(old)
    return source.replace(old, new)

def ufs(source):
    return replace(source, 'if (enable && atomic_read(&host->num_reqs_threshold))',
        '''/* Failed unvotes survive suspend. Retry even without new I/O. */
	if (enable && (READ_ONCE(host->cur_freq_vote) ||
		       atomic_read(&host->num_reqs_threshold)))''')

def gpu(source):
    return replace(source,
        'return recent >= FLOOR || (profile <= 1 && total >= 2ULL * idle);',
        '''if (recent >= FLOOR)
		return true;
	if (profile > 1)
		return false;
	/* Multiple small idle samples. Drop a trace of old work (<0.25%)
	 * one half-window sooner. Retain the full window near 1%.
	 */
	if (busy * 400 < total)
		return total >= idle + idle / 2;
	return total >= 2ULL * idle;''')

def zram(source):
    i = source.index('static ssize_t recompress_store(')
    j = source.index('page = alloc_page(GFP_KERNEL);', i)
    assert 'down_read(&zram->init_lock)' in source[i:j]
    assert 'prio_max = min(' in source[i:j]
    return source[:j] + '''/* No secondary stream: avoid allocating and walking every slot.
	 * init_lock keeps the compressor array stable through the scan.
	 */
	while (prio < prio_max && !zram->comps[prio])
		prio++;
	if (prio == prio_max) {
		ret = len;
		goto release_init_lock;
	}

	''' + source[j:]

def function(src, name):
    i = src.index(name)
    return src[i:src.index('\n}', i)+2]+'\n'

def test(g, z):
    c = """
#include <stdint.h>
#include <stdbool.h>
#include <assert.h>
typedef uint64_t u64;
#define FLOOR 5000
#define MIN_BUSY 1000
""" + function(g, 'static bool marble_quiet_bin(') + """
static int scan(unsigned mask, unsigned prio, unsigned prio_max) {
    struct dev { int comps[4]; } dev, *zram=&dev;
    int ret=0,len=8;
    for(int i=0;i<4;i++) dev.comps[i]=mask&(1<<i);
""" + z.split('init_lock keeps the compressor array stable through the scan.')[1].split('*/',1)[1].split('page = alloc_page')[0] + """
    return prio;
release_init_lock:
    return ret;
}
int main(void) {
    for(unsigned m=0;m<16;m++) for(unsigned p=1;p<4;p++) {
        unsigned expected=8;
        for(unsigned j=p;j<4;j++) if(m&(1<<j)){expected=j;break;}
        assert(scan(m,p,4)==(int)expected);
        assert(scan(m,p,p+1)==((m&(1<<p))?(int)p:8));
    }
    for(unsigned p=0;p<4;p++) {
        assert(!marble_quiet_bin(74999,1,1,p,50000));
        assert(marble_quiet_bin(75000,1,1,p,50000)==(p<2));
        assert(!marble_quiet_bin(80000,200,1,p,50000));
        assert(marble_quiet_bin(100000,500,1,p,50000)==(p<2));
        assert(!marble_quiet_bin(100000,1000,5000,p,50000));
        assert(!marble_quiet_bin(50000,500,5000,p,50000));
        assert(marble_quiet_bin(50000,1,5000,p,50000));
    }
}
"""
    with tempfile.TemporaryDirectory() as d:
        exe = d + '/test'
        subprocess.run(['cc','-Wall','-Werror','-x','c','-o',exe,'-'],input=c,text=True,check=True)
        subprocess.run([exe],check=True)

if __name__ == '__main__':
    files = {f:Path('src/drivers/'+name) for f,name in [
        (ufs,'ufs/host/ufs-qcom.c'),(gpu,'devfreq/governor_msm_adreno_tz.c'),
        (zram,'block/zram/zram_drv.c')]}
    staged = {f:f(p.read_text()) for f,p in files.items()}
    test(staged[gpu], staged[zram])
    for f,p in files.items():
        p.write_text(staged[f])
