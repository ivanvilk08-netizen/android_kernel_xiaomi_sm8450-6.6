"""Reject mismatched workflow provenance, reused kernels and identical variants."""
import os,hashlib,zipfile,json,sys
previous={'ba4eb4f15d5a7420dbf0db7daac1402aac67a367fa6a6297b181966889e9973b',
          '6cabe59c355f2f64146622191921e81199840be22466b605cf500413ddea8a10'}
def check(config,actual,run,commit):
    if str(config['developer_actions_run'])!=run or config['patch_overlay_commit']!=commit:
        raise ValueError('Different workflow run or source revision')
    if len(set(actual.values()))!=2 or set(actual.values()) & previous:
        raise ValueError('Repeated variant or kernel from 107')
    if any(config['run50836339879'][k]['image']!=actual[k] for k in ('nova','rootless')):
        raise ValueError('Kernel differs from manifest')
if __name__=='__main__':
    with zipfile.ZipFile(sys.argv[1]) as z:
        config=json.loads(z.read('profile.json'))
        actual={k:hashlib.sha256(z.read('kernels/'+k)).hexdigest() for k in ('nova','rootless')}
    check(config,actual,os.environ['BUILD_ID'],os.environ['BUILD_SHA'])
    print('108 verified',actual)
