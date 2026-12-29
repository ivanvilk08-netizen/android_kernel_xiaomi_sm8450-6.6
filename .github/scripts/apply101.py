"""Marble 101: apply each reviewed base delta once, then handle UFS provider deferral."""
from pathlib import Path
import re
import subprocess
import tempfile

def apply_base():
    chunks = re.split(r'(?m)^From (?=[a-f0-9]{40}\n)',Path(__file__).with_name('base101.patch').read_text())[1:]
    assert len(chunks)==4
    for chunk in chunks:
        cmd=['git','-C','src','apply','--whitespace=error-all']
        data=chunk[chunk.index('--- a/'):].encode()
        if subprocess.run(cmd+['--check'],input=data,capture_output=True).returncode:
            subprocess.run(cmd+['--check','--reverse'],input=data,check=True)
            print('Already present',chunk[:40])
        else:
            subprocess.run(cmd,input=data,check=True)
            print('Base update',chunk[:40])

def transform(s):
    def edit(old,new):
        nonlocal s
        assert s.count(old)==1,old
        s=s.replace(old,new)
    edit('int err;\n\n	err = ufs_qcom_parse_reg_info(host, "qcom,vccq-parent", &vccq_parent);',
         'int first_err, err;\n\n	first_err = ufs_qcom_parse_reg_info(host, "qcom,vccq-parent", &vccq_parent);')
    edit('	/* Detect ufs VCCQ or VCCQ2 parent vreg to vote on */',
'''	/* Do not treat a pending provider as an absent optional rail.
	 * If only one rail is described keep the original fallback.
	 */
	if (first_err == -ENOMEM || err == -ENOMEM)
		return ERR_PTR(-ENOMEM);
	if ((first_err == -EPROBE_DEFER && (host->ufs_gen_type || !vccq2_parent)) ||
	    (err == -EPROBE_DEFER && (!host->ufs_gen_type || !vccq_parent)))
		return ERR_PTR(-EPROBE_DEFER);

	/* Detect ufs VCCQ or VCCQ2 parent vreg to vote on */''')
    edit('	host->parent_vreg = ufs_qcom_setup_vreg_to_enable(host);',
'''	host->parent_vreg = ufs_qcom_setup_vreg_to_enable(host);
	if (IS_ERR(host->parent_vreg)) {
		err = PTR_ERR(host->parent_vreg);
		host->parent_vreg = NULL;
		goto out_disable_vddp;
	}''')
    i=s.index('err = ufs_qcom_parse_reg_info(host, "qcom,vddp-ref-clk"')
    j=s.index('	err = phy_init(host->generic_phy);',i)
    assert s[i:j].strip().endswith('&host->vddp_ref_clk);')
    s=s[:j]+'''	if (err == -EPROBE_DEFER || err == -ENOMEM)
		goto out_variant_clear;

'''+s[j:]
    return s

def test(s):
    a=s.index('static struct ufs_vreg *ufs_qcom_setup_vreg_to_enable(')
    b=s.index('\n}',a)+2
    c=r"""
#include <assert.h>
#include <stddef.h>
#include <errno.h>
#define EPROBE_DEFER 517
#define ERR_PTR(n) ((struct ufs_vreg *)(long)(n))
#define dev_info(...) ((void)0)
struct ufs_vreg {int id;} rails[2];
struct ufs_qcom_host {int ufs_gen_type; struct ufs_vreg *parent_vreg;};
int error[2],idx;
int ufs_qcom_parse_reg_info(struct ufs_qcom_host *h, char *name, struct ufs_vreg **p){
    int i=idx++;
    if (!error[i]) *p=&rails[i];
    return error[i];
}
""" + s[a:b] + """
int main(void){
 int rc[]={0,-ENODEV,-EPROBE_DEFER,-ENOMEM};
 for(int g=0;g<2;g++)for(int i=0;i<4;i++)for(int j=0;j<4;j++){
    struct ufs_qcom_host h={.ufs_gen_type=g};
    idx=0;error[0]=rc[i];error[1]=rc[j];
    struct ufs_vreg *r=ufs_qcom_setup_vreg_to_enable(&h);
    int pref=!g, alt=g;
    if(i==3||j==3)assert(r==ERR_PTR(-ENOMEM));
    else if(!error[pref])assert(r==&rails[pref]);
    else if(error[pref]==-EPROBE_DEFER||error[alt]==-EPROBE_DEFER)assert(r==ERR_PTR(-EPROBE_DEFER));
    else assert(r==(error[alt]?NULL:&rails[alt]));
 }
}
"""
    with tempfile.TemporaryDirectory() as d:
        subprocess.run(['cc','-Wall','-Werror','-x','c','-o',d+'/test','-'],input=c,text=True,check=True)
        subprocess.run([d+'/test'],check=True)
    print('32 UFS provider scenarios passed')

if __name__=='__main__':
    apply_base()
    p=Path('src/drivers/ufs/host/ufs-qcom.c')
    new=transform(p.read_text())
    test(new)
    p.write_text(new)
