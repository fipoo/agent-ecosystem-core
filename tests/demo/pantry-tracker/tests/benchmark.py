"""Small local API/data-layer timing check, not a production capacity claim."""
import json, statistics, sys, tempfile, time
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import create_item,list_items
with tempfile.TemporaryDirectory(prefix='pantry-perf-') as d:
 db=str(Path(d)/'x.sqlite3')
 for i in range(100): create_item(db,{'name':f'Item {i}','quantity':i%999+1})
 samples=[]
 for _ in range(50):
  t=time.perf_counter(); rows=list_items(db); samples.append((time.perf_counter()-t)*1000)
 s=sorted(samples); p95=s[min(len(s)-1,int(len(s)*.95))]
 print(json.dumps({'rows':len(rows),'sample_count':len(samples),'list_latency_ms_median':statistics.median(samples),'list_latency_ms_p95':p95,'target_ms':300,'passed':p95<300,'python':sys.version.split()[0]},indent=2))
