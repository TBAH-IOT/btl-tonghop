"""Read existing numeric logs; no camera/model/ground-truth inference."""
import argparse,csv,json,hashlib
from collections import Counter
from pathlib import Path

def analyze(path):
    data=path.read_bytes(); digest=hashlib.sha256(data).hexdigest()
    if path.suffix=='.csv':
        rows=list(csv.DictReader(data.decode().splitlines()))
        selected=[r for r in rows if 'pad_label' in r]
        reasons=Counter(r['reason'] for r in selected)
        quality=Counter();contexts=Counter();multiface=0;scored=0
        for r in selected:
            scored+=bool(r['pad_score']);multiface+=int(r['face_count'])>1
            metadata=json.loads(r.get('quality_json') or '{}')
            for f in (metadata.get('quality',{}).get('detection') or {}).get('faces',[]):
                quality.update(f.get('quality_reasons',[]));contexts[f.get('context_status','NOT_RECORDED')]+=1
        return dict(source_sha256=digest,frames=len(selected),raw_reasons=dict(reasons),
            quality_subreasons=dict(quality),context_status=dict(contexts),scored=scored,
            multiface_frames=multiface,recall='NOT_MEASURED; annotated face boxes absent',
            repeated_pixels='NOT_MEASURED; pixels absent',diagnostic_scope='Recorded frames, not independent trials')
    rows=[json.loads(line) for line in data.decode().splitlines() if line.strip()]
    frames=[r for r in rows if r.get('event')=='face_frame']
    return dict(source_sha256=digest,frames=len(frames),
        quality_subreasons=dict(Counter(q for r in frames for t in r.get('tracks',[]) for q in t['quality_reasons'])),
        identity_reasons=dict(Counter(t['reason'] for r in frames for t in r.get('identities',[]))),
        liveness_reasons=dict(Counter(t['reason'] for r in frames for t in r.get('liveness',[]))),
        recall='NOT_MEASURED; annotated face boxes absent')

def main():
    p=argparse.ArgumentParser();p.add_argument('paths',type=Path,nargs='+');a=p.parse_args()
    print(json.dumps({str(path):analyze(path) for path in a.paths},ensure_ascii=False,indent=2))
if __name__=='__main__':main()
