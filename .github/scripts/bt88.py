"""Marble 88: backport only the Bluetooth HAL layout, never a prebuilt module.
Adapted from Evolution-X-Devices/kernel_xiaomi_sm8450-modules
6d7431efb8a676710e42f44f5c23652be9308abc (ac7e70cb0e6352cb370159d4ab18b77808fd6cb4).
"""
from pathlib import Path
import tempfile, subprocess
p=Path("modules/qcom/opensource/bt-kernel/pwr/btpower.c")
s=p.read_text()
anchor="static long bt_ioctl(struct file *file, unsigned int cmd, unsigned long arg)"
old="if (copy_to_user((void __user *)arg, &power_src, sizeof(power_src))) {"
assert s.count(anchor)==1 and s.count(old)==1
assert old in s.split('case BT_CMD_GETVAL_POWER_SRCS:')[1].split('break;')[0]
helper="""/*
 * The BT HAL still reads the 5.10 layout: int[32], one array for BT and
 * platform sources, without the ANT and WLAN_AON entries 6.6 added.
 * A bigger copy overruns its stack buffer.
 */
static int copy_power_srcs_legacy(void __user *arg)
{
\tint legacy[BT_POWER_SRC_SIZE - 4];
\tint itr, j = 0;

\tBUILD_BUG_ON(sizeof(legacy) != 32 * sizeof(int));

\tfor (itr = 0; itr < BT_POWER_SRC_SIZE; itr++) {
\t\tif (itr == BT_VDD_ANT_LDO || itr == BT_VDD_WLAN_AON_LDO ||
\t\t    itr == BT_VDD_ANT_LDO_CURRENT ||
\t\t    itr == BT_VDD_WLAN_AON_LDO_CURRENT)
\t\t\tcontinue;
\t\t/* GPIOs live in platform_state; bt_state only has placeholders */
\t\tlegacy[j++] = power_src.platform_state[itr] != PWR_SRC_NOT_AVAILABLE ?
\t\t\tpower_src.platform_state[itr] : power_src.bt_state[itr];
\t}

\treturn copy_to_user(arg, legacy, sizeof(legacy)) ? -EFAULT : 0;
}

"""
s=s.replace(anchor,helper+anchor).replace(old,'if (copy_power_srcs_legacy((void __user *)arg)) {')
assert '#define PWR_SRC_INIT_STATE_IDX 0' in s and '#define PWR_SRC_NOT_AVAILABLE -2' in s
enum=s[s.index('enum power_src_pos {'):]
enum=enum[:enum.index('};')+2]
test=r"""
#include <assert.h>
#include <errno.h>
#include <string.h>
#define PWR_SRC_INIT_STATE_IDX 0
#define PWR_SRC_NOT_AVAILABLE -2
#define BUILD_BUG_ON(x) _Static_assert(!(x), "layout")
#define __user
static int copy_to_user(void *p, const void *b, size_t n) {
 assert(n==32*sizeof(int));
 if (!p) return 1;
 memcpy(p,b,n);
 return 0;
}
"""+enum+"""
static struct { int bt_state[BT_POWER_SRC_SIZE],platform_state[BT_POWER_SRC_SIZE]; } power_src;
"""+helper+"""
int main(void) {
 int out[34]={0};
 for(int m=0;m<3;m++) {
  for(int i=0;i<36;i++){
   power_src.bt_state[i]=100+i;
   power_src.platform_state[i]=(m==0 || (m==1 && i%2)) ? -2 : 300+i;
  }
  assert(!copy_power_srcs_legacy(out+1));
  assert(out[0]==0 && out[33]==0);
  for(int j=0;j<32;j++){
   int i=j+(j>=14?2:0)+(j>=30?2:0);
   assert(out[j+1]==((m==0 || (m==1 && i%2))?100:300)+i);
  }
 }
 assert(copy_power_srcs_legacy(NULL)==-EFAULT);
}
"""
with tempfile.TemporaryDirectory() as d:
 exe=d+'/bt'
 subprocess.run(['gcc','-Wall','-Werror','-std=gnu11','-x','c','-','-o',exe],input=test.encode(),check=True)
 subprocess.run([exe],check=True)
p.write_text(s)
print('Marble 88 BT: 32 legacy indices, platform priority, boundaries and EFAULT passed')
