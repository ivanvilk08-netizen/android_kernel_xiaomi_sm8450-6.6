from pathlib import Path
import tempfile,subprocess
s=Path('src/drivers/block/zram/zram_drv.c').read_text()
i=s.index('static unsigned long alloc_block_bdev(')
c="""
#include <assert.h>
struct zram {unsigned long nr_pages; unsigned long *bitmap;struct {int bd_count;}stats;};
static int collision,steps;
static unsigned long find_next_zero_bit(unsigned long *map,unsigned long n,unsigned long p){
 for(;p<n;p++){steps++; if(!(*map&(1UL<<p)))break;}
 return p;
}
static int test_and_set_bit(unsigned long p,unsigned long *m){
 assert(p && p<64); unsigned long v=1UL<<p;assert(!(*m&v));*m|=v;
 if(collision){collision=0;return 1;}return 0;
}
#define atomic64_inc(p) (++*(p))
"""+s[i:s.index('\n}',i)+2]+"""
int main(void){
 for(unsigned n=0;n<=12;n++)for(unsigned m=0;m<(1U<<n);m++)
 for(unsigned start=1;start<=n+1;start++)for(int race=0;race<2;race++){
  unsigned long map=m,cursor=start;
  struct zram z={n,&map,{0}};
  collision=race;
  unsigned free=0;
  for(unsigned k=1;k<n;k++)free+=!(m&(1U<<k));
  unsigned long r=alloc_block_bdev(&z,&cursor);
  assert(!!r==(free>race));assert(z.stats.bd_count==!!r);
  if(r)assert(r<n && !(m&(1U<<r)) && cursor==r+1);
  assert((map&1)==(m&1));
 }
 unsigned long map=0,cursor=1;
 struct zram z={64,&map,{0}};steps=collision=0;
 for(unsigned i=1;i<64;i++)assert(alloc_block_bdev(&z,&cursor)==i);
 assert(steps==63);
 map&=~(1UL<<4);cursor=40;
 assert(alloc_block_bdev(&z,&cursor)==4);
}
"""
with tempfile.TemporaryDirectory() as d:
    subprocess.run(['cc','-x','c','-Wall','-Werror','-O2','-o',d+'/test','-'],input=c,text=True,check=True)
    subprocess.run([d+'/test'],check=True)
print('ZRAM bitmap wrap, collisions, full, empty, reserved zero and sequential scan passed')
