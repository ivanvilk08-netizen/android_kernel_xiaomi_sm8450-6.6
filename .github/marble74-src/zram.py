from pathlib import Path
z=Path('src/drivers/block/zram/zram_drv.c')
s=z.read_text()
# Some stable bases already pair both stack BIOs.
for prefix in ('err','zw->error'):
 anchor=prefix+' = submit_bio_wait(&bio);'
 assert s.count(anchor)==1
 tail=s.split(anchor)[1].lstrip()
 if not tail.startswith('bio_uninit(&bio);'):
  s=s.replace(anchor,anchor+'\n'+('\t\t' if prefix=='err' else '\t')+'bio_uninit(&bio);')
assert s.count('submit_bio_wait(&bio);')==2
for t in s.split('submit_bio_wait(&bio);')[1:]:assert t.lstrip().startswith('bio_uninit(&bio);')
z.write_text(s)
