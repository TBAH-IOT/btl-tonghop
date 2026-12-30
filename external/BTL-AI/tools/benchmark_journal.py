"""Measure existing full-snapshot fsync overhead on local numeric fixtures."""
import argparse,json,tempfile,time,statistics
from pathlib import Path
from evaluation.pad_protocol import write_json

def benchmark(frames=160,repeats=3):
    results=[];sizes=[]
    for repeat in range(repeats):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'pending.json';journal={'spec':{'notes':'EXAMPLE_ONLY'},'frames':[]}
            for i in range(frames):
                journal['frames'].append(dict(frame_idx=i,pad_score=.5,pad_label='UNKNOWN',
                    ever_accepted_live=False,quality_json='EXAMPLE_ONLY:'+('x'*2000)))
                t=time.perf_counter();write_json(p.with_suffix('.tmp'),journal);p.with_suffix('.tmp').replace(p)
                results.append((time.perf_counter()-t)*1000);sizes.append(p.stat().st_size)
    values=sorted(results)
    return dict(scope='LOCAL_SYNTHETIC_JOURNAL_IO_ONLY; NOT_CAMERA_OR_NANO',frames=frames,repeats=repeats,
        writes=len(values),p50_ms=statistics.median(values),p95_ms=values[int(.95*(len(values)-1))],max_ms=max(values),
        total_written_bytes=sum(sizes),max_snapshot_bytes=max(sizes),
        policy='Retain atomic fsync snapshot unless measured I/O is a bottleneck on target; no durability change made')

def main():
    p=argparse.ArgumentParser();p.add_argument('--frames',type=int,default=160);p.add_argument('--repeats',type=int,default=3);a=p.parse_args()
    if not 1<=a.frames<=1000 or not 1<=a.repeats<=10:raise ValueError('Bounded benchmark only')
    print(json.dumps(benchmark(a.frames,a.repeats),indent=2))
if __name__=='__main__':main()
