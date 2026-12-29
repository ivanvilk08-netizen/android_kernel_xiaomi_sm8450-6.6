"""Preserve module membership and ramdisk record length, order board dependencies."""
import tomllib

def order(t):
    return tomllib.loads(t.decode())['modules']['load']

def arrange(t):
    lines=t.decode().splitlines(keepends=True)
    old=order(t)
    def move(n):
        line,=[v for v in lines if v.strip()=='"'+n+'",']
        lines.remove(line)
        i,=[i for i,v in enumerate(lines) if v.strip()=='"phy-generic",']
        lines.insert(i,line)
    for n in ('pinctrl-msm','qcom-pdc','cmd-db','qcom_rpmh',
              'debug-regulator','proxy-consumer','gdsc-regulator','clk-qcom',
              'clk-rpmh','rpmh-regulator','gcc-waipio'):
        move(n)
    out=''.join(lines).encode()
    assert len(out)==len(t)
    new=order(out)
    assert sorted(old)==sorted(new) and len(new)==len(set(new))
    check(out)
    return out

def check(t):
    seq=order(t)
    for chain in [
        'cmd-db qcom_rpmh clk-rpmh gcc-waipio phy-msm-snps-hs dwc3-msm',
        'debug-regulator proxy-consumer gdsc-regulator clk-qcom gcc-waipio eud dwc3-msm',
        'qcom_rpmh rpmh-regulator msm_gpi i2c-msm-geni repeater repeater-i2c-eusb2 phy-msm-snps-eusb2 dwc3-msm',
        'qcom-scm pinctrl-msm msm_gpi spi-msm-geni xiaomi_touch qts goodix_ts goodix_tee',
        'qcom-pdc dwc3-msm ucsi_qti_glink fsa4480-i2c',
        'qti_pmic_glink ucsi_qti_glink',
        'panel_event_notifier goodix_ts']:
        positions=[seq.index(n) for n in chain.split()]
        assert sorted(positions)==positions,chain

def validate_usb(nodes):
    root='/soc/ssusb@a600000'
    ctrl=root+'/dwc3@a600000'
    ucsi='/soc/qcom,pmic_glink/qcom,ucsi'
    for dev in (root,ctrl,ucsi):
        assert nodes[dev].get('status',(0,b'okay\0'))[1] in (b'ok\0',b'okay\0')
    assert nodes[ctrl]['dr_mode'][1]==b'otg\0'
    assert all('usb-role-switch' in nodes[p] for p in (root, ctrl))
    a=nodes[root+'/port/endpoint']
    b=nodes[ucsi+'/connector/port/endpoint']
    for src,dst in [(a,b),(b,a)]:
        assert src['remote-endpoint'][1]==dst['phandle'][1]
