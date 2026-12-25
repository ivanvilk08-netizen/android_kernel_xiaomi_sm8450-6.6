from pathlib import Path
import tempfile,subprocess,sys
src=Path(sys.argv[1])
def func(path, sig):
    s=(src/path).read_text()
    i=s.index(sig)
    return s[i:s.index("\n}",i)+2]
c=r'''
#include <assert.h>
#include <stdbool.h>
#include <errno.h>
#include <limits.h>
#define ARRAY_SIZE(x) (sizeof(x)/sizeof(x[0]))
#define READ_ONCE(x) (x)
static unsigned int marble_profile;
typedef unsigned int u32;
struct ufs_hba {int dev;};
#define TX_FSM_HIBERN8 1
#define HBRN8_POLL_TOUT_MS 1
#define msecs_to_jiffies(t) (t)
#define time_before(t,x) ((t)<(x))
#define time_after_eq(t,x) ((t)>=(x))
#define dev_err(...) ((void)0)
static unsigned long jiffies;
#define usleep_range(a,b) (++jiffies)
#define ufshcd_dme_get(hba,attr,out) sample(out)
static int reads,rc;
static u32 states[2];
int sample(u32 *out){assert(reads<2); *out=states[reads++];return rc;}
'''
for path,sig in [('kernel/sched/walt/input-boost.c','static unsigned int marble_input_us('),
                 ('drivers/devfreq/governor_msm_adreno_tz.c','static unsigned int marble_idle_us('),
                 ('drivers/block/zram/zram_drv.c','static bool page_same_filled('),
                 ('drivers/ufs/host/ufs-qcom.c','static int ufs_qcom_check_hibern8(')]:
    c+=func(path,sig)+'\n'
c+=r'''
int main(void){
 unsigned long a[PAGE_SIZE/sizeof(unsigned long)],out=0;
 for(unsigned long x=0;x<3;x++){
  unsigned long value=x==2?ULONG_MAX:x;
  for(unsigned i=0;i<ARRAY_SIZE(a);i++)a[i]=value;
  assert(page_same_filled(a,&out)&&out==value);
  for(unsigned i=0;i<ARRAY_SIZE(a);i++){
   a[i]^=1;assert(!page_same_filled(a,&out));a[i]^=1;
  }
 }
 unsigned cpu[]={200000,150000,100000,125000,150000};
 unsigned gpu[]={33334,50000,66667,83334,50000};
 for(int i=0;i<5;i++){
  marble_profile=i==4?UINT_MAX:(unsigned)i;
  assert(cpu[i]==marble_input_us()&&gpu[i]==marble_idle_us());
 }
 struct ufs_hba h={0};
 states[0]=1;assert(!ufs_qcom_check_hibern8(&h)&&reads==1);
 reads=0;states[0]=0;states[1]=1;assert(!ufs_qcom_check_hibern8(&h)&&reads==2);
 reads=0;states[1]=0;assert(ufs_qcom_check_hibern8(&h)==-ETIMEDOUT&&reads==2);
 reads=0;rc=-EIO;assert(ufs_qcom_check_hibern8(&h)==-EIO&&reads==1);
}
'''
with tempfile.TemporaryDirectory() as d:
    for size in (4096,16384,65536):
        exe=Path(d)/'check'
        subprocess.run(['gcc','-O2','-Wall','-Werror','-fsanitize=undefined','-fno-sanitize-recover=all',f'-DPAGE_SIZE={size}','-x','c','-o',exe,'-'],input=c,text=True,check=True)
        subprocess.run([exe],check=True)
print('ZRAM word coverage, UFS retries, profile bounds passed')
