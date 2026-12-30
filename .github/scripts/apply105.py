"""Marble 105, after the 104 checks."""
from pathlib import Path
def edit(path,*pairs):
    p=Path(path)
    s=p.read_text()
    for old,new,count in pairs:
        assert s.count(old)==count,(path,old,s.count(old))
        s=s.replace(old,new)
    p.write_text(s)
edit('src/kernel/sched/walt/input-boost.c',
('ktime_to_us(ktime_get())','ktime_to_us(ktime_get_boottime())',5),
('static atomic64_t last_input_time','/* Include suspend in both the event gate and the work budget. */\nstatic atomic64_t last_input_time',1))
edit('src/drivers/ufs/host/ufs-qcom.c',
('''	/* A zero delay would requeue the monitor continuously. */
	if (!val)''','''	/* msecs_to_jiffies treats a negative signed input as infinity. */
	if (!val || val > INT_MAX)''',1),
('''	if (cur_thres > high && !host->cur_freq_vote) {''','''	/* Equal policy limits leave no frequency vote to keep the worker
	 * alive. Still release a high-priority IRQ vote on a quiet window.
	 */
	if (cur_thres > high && !host->cur_freq_vote) {''',1),
('''	} else if ((!cur_thres || cur_thres < low) && host->cur_freq_vote) {''','''	} else if ((!cur_thres || cur_thres < low) &&
		   (host->cur_freq_vote || atomic_read(&host->hi_pri_en))) {''',1),
('''	if (host->cur_freq_vote || atomic_read(&host->num_reqs_threshold))''','''	if (host->cur_freq_vote || atomic_read(&host->hi_pri_en) ||
	    atomic_read(&host->num_reqs_threshold))''',1))
p='modules/qcom/opensource/graphics-kernel/kgsl_pwrctrl.c'
s=Path(p).read_text()
i=s.index('\t/*',s.index('ret = kstrtou32',s.index('static ssize_t idle_timer_store(')))
j=s.index('\t\treturn -EINVAL;',i)
assert 'jiffies_to_usecs(MAX_JIFFY_OFFSET)' in s[i:j]
edit(p,(s[i:j],'''	/* kgsl_start_idle_timer consumes milliseconds. Values above INT_MAX
	 * become an infinite delay when converted with msecs_to_jiffies.
	 */
	if (val > INT_MAX)
''',1))
edit('src/drivers/block/zram/zram_drv.c',
('''static unsigned long alloc_block_bdev(struct zram *zram)
{
	unsigned long blk_idx = 1;
retry:
	/* skip 0 bit to confuse zram.handle = 0 */
	blk_idx = find_next_zero_bit(zram->bitmap, zram->nr_pages, blk_idx);
	if (blk_idx == zram->nr_pages)
		return 0;

	if (test_and_set_bit(blk_idx, zram->bitmap))
		goto retry;

	atomic64_inc(&zram->stats.bd_count);
	return blk_idx;
}''','''/* Local next-fit cursor. Never reserve slot zero, and wrap once for
 * holes freed behind the cursor. Concurrent scans still claim atomically.
 */
static unsigned long alloc_block_bdev(struct zram *zram, unsigned long *cursor)
{
	unsigned long limit = zram->nr_pages;
	unsigned long start = *cursor < limit ? *cursor : 1;
	unsigned long pos = start;

	if (limit <= 1)
		return 0;
	for (;;) {
		pos = find_next_zero_bit(zram->bitmap, limit, pos);
		if (pos == limit) {
			if (limit == start || start == 1)
				return 0;
			limit = start;
			pos = 1;
			continue;
		}
		if (!test_and_set_bit(pos, zram->bitmap))
			break;
		pos++;
	}
	*cursor = pos + 1;
	atomic64_inc(&zram->stats.bd_count);
	return pos;
}''',1),
('unsigned long blk_idx = 0;', 'unsigned long blk_idx = 0, cursor = 1;',1),
('blk_idx = alloc_block_bdev(zram);','blk_idx = alloc_block_bdev(zram, &cursor);',1))
edit('modules/qcom/opensource/video-driver/driver/vidc/src/msm_vidc_power.c',
('''		if (retire && msm_vidc_set_buses(inst))
			i_vpr_e(inst, "failed to retire idle bus vote\\n");''','''		if (retire) {
			/* Recompute shared clocks before releasing bandwidth.
			 * Reuse the aggregate paths, including other active sessions.
			 */
			int clk_rc = msm_vidc_set_clocks(inst);
			int bus_rc = msm_vidc_set_buses(inst);

			if (clk_rc || bus_rc) {
				mutex_lock(&core->lock);
				if (!inst->max_input_data_size)
					inst->active = true;
				mutex_unlock(&core->lock);
				i_vpr_e(inst, "idle votes failed: clk %d bus %d\\n",
					clk_rc, bus_rc);
			}
		}''',1))
