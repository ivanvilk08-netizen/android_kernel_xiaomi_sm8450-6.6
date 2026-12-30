"""One-time Marble reclaim defaults. Never override explicit platform writes."""
from pathlib import Path
import tempfile,subprocess
p=Path('src/mm/page_alloc.c')
s=p.read_text()
helper="""/* Approximate 12 GiB x 0.1% spacing on an 8 GiB board too.
 * Account for reserved pages. Leave other sizes and platform settings alone.
 */
static int __init marble_wmark_default(unsigned long pages)
{
	unsigned long mib = pages >> (20 - PAGE_SHIFT);

	if (mib >= 6144 && mib < 9216)
		return 15;
	if (mib >= 10240 && mib < 13312)
		return 10;
	return 0;
}

static void __init marble_init_reclaim(void)
{
	int scale = marble_wmark_default(totalram_pages());

	if (scale && READ_ONCE(watermark_scale_factor) == 10) {
		WRITE_ONCE(watermark_scale_factor, scale);
		pr_info("marble106: initial watermark scale %d\\n", scale);
	}
}

"""
anchor='int __meminit init_per_zone_wmark_min(void)\n{'
assert s.count(anchor)==1
# One-shot initcall, never invoke __init code on hotplug.
line='postcore_initcall(init_per_zone_wmark_min)'
assert s.count(line)==1
s=s.replace(line,helper+"""static int __init marble_init_wmarks(void)
{
	marble_init_reclaim();
	return init_per_zone_wmark_min();
}
postcore_initcall(marble_init_wmarks)""")
p.write_text(s)
c="""#include <assert.h>
#define __init
#define PAGE_SHIFT 12
#define READ_ONCE(x) (x)
#define WRITE_ONCE(x,y) ((x)=(y))
#define pr_info(...)
static int watermark_scale_factor=10;
static unsigned long ram;
#define totalram_pages() (ram)
"""+helper+"""
int main(void){
 assert(marble_wmark_default(6000UL<<8)==0);
 assert(marble_wmark_default(6144UL<<8)==15);
 assert(marble_wmark_default(9216UL<<8)==0);
 assert(marble_wmark_default(10240UL<<8)==10);
 assert(marble_wmark_default(13312UL<<8)==0);
 ram=7500UL<<8; marble_init_reclaim();assert(watermark_scale_factor==15);
 watermark_scale_factor=25;marble_init_reclaim();assert(watermark_scale_factor==25);
 ram=11200UL<<8;watermark_scale_factor=10;marble_init_reclaim();assert(watermark_scale_factor==10);
}
"""
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['cc','-x','c','-Wall','-Werror','-O2','-o',d+'/test','-'],input=c,text=True,check=True)
    subprocess.run([d+'/test'],check=True)
print('Marble 8/12 GiB and fallback reclaim checks passed')
