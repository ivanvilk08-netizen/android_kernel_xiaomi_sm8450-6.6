"""Release host_lock before decoding the UFS test bus selector, including invalid values."""
from pathlib import Path
import subprocess
import tempfile

def patch(src):
    start=src.index('static bool ufs_qcom_testbus_cfg_is_ok(')
    stop=src.index('/*',start)
    assert src.count('ufs_qcom_testbus_cfg_is_ok(')==3
    src=src[:start]+src[stop:]
    start=src.index('int ufs_qcom_testbus_config(struct ufs_qcom_host *host)\n{')
    end=src.index('\n}',start)+2
    body=src[start:end]
    assert body.count('spin_lock_irqsave(')==body.count('spin_unlock_irqrestore(')==1
    assert 'if (!ufs_qcom_testbus_cfg_is_ok(host))\n		return -EPERM;' in body
    body=body.replace('int reg;', 'int reg;\n	u32 major_sel, minor_sel;')
    a=body.index('	if (in_task())')
    b=body.index('	case TSTBUS_UAWM:')
    body=body[:a]+'''	/* Keep the same selector for validation and programming. */
	if (in_task()) {
		spin_lock_irqsave(hba->host->host_lock, flags);
		major_sel = READ_ONCE(host->testbus.select_major);
		minor_sel = READ_ONCE(host->testbus.select_minor);
		spin_unlock_irqrestore(hba->host->host_lock, flags);
	} else {
		major_sel = READ_ONCE(host->testbus.select_major);
		minor_sel = READ_ONCE(host->testbus.select_minor);
	}

	switch (major_sel) {
'''+body[b:]
    a=body.index('	/*\n	 * No need for a default case')
    b=body.index('	ufshcd_rmwl(host->hba, TEST_BUS_SEL,',a)
    body=body[:a]+'''	default:
		dev_err(hba->dev, "%s: invalid UFS test bus selector %u\\n",
			__func__, major_sel);
		return -EPERM;
	}
	mask <<= offset;

'''+body[b:]
    body=body.replace('(u32)host->testbus.select_major << 19','major_sel << 19')
    body=body.replace('(u32)host->testbus.select_minor << offset','minor_sel << offset')
    assert body.count('host->testbus.')==4
    return src[:start]+body+src[end:],body

def test(src,body):
    a=src.rindex('enum {',0,src.index('TSTBUS_UAWM,'))
    enum=src[a:src.index('};',a)+2]
    c=r"""
#include <stdint.h>
#include <errno.h>
#include <assert.h>
typedef uint32_t u32;
struct ufs_hba {int unused;};
struct ufs_qcom_host {struct ufs_hba *hba; struct {uint8_t select_major,select_minor;} testbus;};
enum {UFS_TEST_BUS_CTRL_0,UFS_TEST_BUS_CTRL_1,UFS_TEST_BUS_CTRL_2,UFS_UNIPRO_CFG,REG_UFS_CFG1};
#define TEST_BUS_SUB_SEL_MASK 31u
#define TEST_BUS_SEL (15u<<19)
static int task,locked,calls,locks;
static u32 values[2],regs[2];
#define in_task() task
#define READ_ONCE(v) (v)
#define spin_lock_irqsave(l,f) do{assert(!locked);locked=1;locks++;(f)=7;}while(0)
#define spin_unlock_irqrestore(l,f) do{assert(locked && (f)==7);locked=0;host->testbus.select_major=255;host->testbus.select_minor=0;}while(0)
#define dev_err(d,...) assert(hba && !locked)
#define mb() assert(!locked)
static void ufshcd_rmwl(struct ufs_hba *hba,u32 mask,u32 val,int reg){
    assert(hba && !locked && calls<2 && mask);
    values[calls]=val;regs[calls++]=reg;
}
static void ufs_qcom_enable_test_bus(struct ufs_qcom_host *h){assert(h && calls==2);calls++;}
""" + enum + body + """
int main(void){
    struct ufs_hba hba={0};
    struct ufs_qcom_host h={.hba=&hba};
    const int shifts[]={24,16,8,0,24,16,8,0,0,8,16,20};
    const int registers[]={0,0,0,0,1,1,1,1,2,2,2,3};
    assert(TSTBUS_MAX==12 && ufs_qcom_testbus_config(NULL)==-EINVAL);
    for(task=0;task<2;task++)for(int i=0;i<256;i++){
        locks=calls=0;
        h.testbus.select_major=i;h.testbus.select_minor=17;
        int ret=ufs_qcom_testbus_config(&h);
        assert(!locked && locks==task);
        if(i>=TSTBUS_MAX) assert(ret==-EPERM && !calls);
        else {
            assert(!ret && calls==3 && values[0]==((u32)i<<19));
            assert(values[1]==(17u<<shifts[i]) && regs[1]==(u32)registers[i]);
        }
    }
}
"""
    with tempfile.TemporaryDirectory() as d:
        path=d+'/test'
        subprocess.run(['cc','-include','stddef.h','-Wall','-Werror','-fsanitize=undefined',
                        '-fno-sanitize-recover=all','-x','c','-o',path,'-'],input=c,text=True,check=True)
        subprocess.run([path],check=True)
    print('UFS test bus passed: 512 selectors/contexts, invalid paths unlocked, stable register mapping')

if __name__=='__main__':
    p=Path('src/drivers/ufs/host/ufs-qcom.c')
    src,body=patch(p.read_text())
    test(src,body)
    p.write_text(src)
