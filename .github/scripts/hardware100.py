"""Audit the merged target, not disconnected overlay fragments."""
from tree79 import num
from collections import Counter

def audit(nodes):
    handles = {}
    counts = Counter()
    for path, props in nodes.items():
        if 'phandle' in props:
            handle, = num(props['phandle'][1])
            if handle in handles or handle in (0,0xffffffff):
                raise ValueError((path,handle))
            handles[handle] = path

    for path, props in nodes.items():
        if props.get('status',(0,b'okay\0'))[1] not in (b'ok\0',b'okay\0'):
            continue
        def links(key, cells=None):
            data = num(props[key][1])
            while data:
                target = handles[data[0]]
                n = 0
                if cells:
                    n, = num(nodes[target][cells][1])
                if len(data) < n+1:
                    raise ValueError((path,key,target))
                counts[key] += 1
                yield target,data[1:n+1]
                data = data[n+1:]

        if path.startswith('/cpus/cpu@') and path.count('/')==2:
            counts['cpus'] += 1
            for key in ('cpu-idle-states','operating-points-v2'):
                if key in props:
                    for target,args in links(key):
                        if key=='cpu-idle-states':
                            for k in ('exit-latency-us','entry-latency-us','min-residency-us'):
                                if k in nodes[target]:
                                    value, = num(nodes[target][k][1])
                                    counts[k] += 1
        if '/cooling-maps/' in path and 'trip' in props:
            (target,_), = links('trip')
            if not target.startswith(path.split('/cooling-maps/')[0]+'/trips/'):
                raise ValueError((path,target))
            for dev,bounds in links('cooling-device','#cooling-cells'):
                if len(bounds)>=2 and 0xffffffff not in bounds[:2] and bounds[0]>bounds[1]:
                    raise ValueError((path,dev,bounds))
        if '/trips/' in path and 'temperature' in props:
            temp, = num(props['temperature'][1])
            counts['trips'] += 1
        if 'interconnects' in props:
            endpoints = list(links('interconnects','#interconnect-cells'))
            if len(endpoints)%2:
                raise ValueError((path,'unpaired interconnect'))
        for key in ('qcom,gpu-freq','qcom,bus-freq','opp-hz','qcom,mdss-dsi-panel-name'):
            if key in props:
                counts[key]+=1
    if counts['cpus']!=8:
        raise ValueError(counts)
    print('Merged DT coverage',dict(counts))
    return counts

if __name__ == '__main__':
    import struct
    def prop(*args):
        return 0,struct.pack('>'+str(len(args))+'I',*args)
    t = {'/cpus/cpu@'+str(i):{'cpu-idle-states':prop(1)} for i in range(8)}
    t['/cpus/cpu@0/cache']={'status':(0,b'okay\0')}
    t['/idle']={'phandle':prop(1)}
    t['/thermal-zones/z/trips/hot']={'phandle':prop(2),'temperature':prop(70000)}
    t['/cooler']={'phandle':prop(3),'#cooling-cells':prop(2)}
    m=t['/thermal-zones/z/cooling-maps/m']={'trip':prop(2),'cooling-device':prop(3,0,1)}
    assert audit(t)['cooling-device']==1
    for bad in [(3,1,0),(3,0),(7,0,1)]:
        m['cooling-device']=prop(*bad)
        try:
            audit(t)
        except (ValueError, KeyError):
            continue
        raise AssertionError(bad)
