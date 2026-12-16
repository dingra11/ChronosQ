"""Independent, intentionally simple reference model and shadow-order research."""
from dataclasses import dataclass
from collections import deque
from pathlib import Path
import csv, io, json, math, os, random, subprocess, tempfile, statistics

ROOT = Path(__file__).resolve().parents[1]
ENGINE = Path(os.environ.get("CHRONOSQ_ENGINE", ROOT / "build/chronosq"))
HEADER = ["ts_ns","seq","type","side","id","price","qty"]

@dataclass(frozen=True)
class Event:
    ts_ns: int; seq: int; type: str; side: str; id: int; price: int; qty: int

def parse_csv(text, max_count=20000):
    reader=csv.DictReader(io.StringIO(text))
    if reader.fieldnames != HEADER: raise ValueError("Expected CSV header: "+",".join(HEADER))
    rows=[]
    for row in reader:
        if None in row or any(v is None for v in row.values()): raise ValueError("Malformed CSV row")
        try:
            e=Event(*(row[k] if k in ("type","side") else int(row[k]) for k in HEADER))
        except (TypeError, ValueError) as exc: raise ValueError("Malformed CSV integer") from exc
        if (len(e.type)!=1 or len(e.side)!=1 or e.ts_ns<0 or e.seq<1 or
            any(abs(getattr(e,k))>10**15 for k in ("ts_ns","seq","id","price","qty"))):
            raise ValueError("Invalid event values")
        if rows and (e.seq<=rows[-1].seq or e.ts_ns<rows[-1].ts_ns): raise ValueError("Non-monotone sequence/time")
        rows.append(e)
        if len(rows)>max_count: raise ValueError("Too many events")
    if not rows: raise ValueError("Empty event feed")
    return rows

def csv_text(events):
    out=io.StringIO(); w=csv.writer(out,lineterminator="\n");w.writerow(HEADER)
    for e in events:w.writerow([getattr(e,k) for k in HEADER])
    return out.getvalue()

class Reference:
    def __init__(self):
        self.book={"B":{},"S":{}}; self.orders={};self.gaps=0;self.rejected=0;self.last_seq=0;self.last_ts=-1;self.volume=0;self.trades=[]
    def best(self,s):
        levels=self.book[s]
        return (max(levels) if s=="B" else min(levels)) if levels else 0
    def delete(self, id):
        side,p,q=self.orders.pop(id); level=self.book[side][p];level.remove(id)
        if not level:del self.book[side][p]
    def apply(self,e):
        if e.seq<=self.last_seq or e.ts_ns<self.last_ts or e.ts_ns<0:raise ValueError("Non-monotone event")
        if self.last_seq:self.gaps+=e.seq-self.last_seq-1
        self.last_seq=e.seq;self.last_ts=e.ts_ns
        if e.type=="C":
            if e.id not in self.orders:self.rejected+=1;return []
            self.delete(e.id);return []
        if e.type!="A" or e.side not in ("B","S") or not 0<e.price<=10**9 or not 0<e.qty<=10**9 or e.id<=0 or e.id in self.orders:
            self.rejected+=1;return []
        rem=e.qty;other="S" if e.side=="B" else "B";tr=[]
        while rem and self.book[other]:
            px=self.best(other)
            if (e.side=="B" and px>e.price) or (e.side=="S" and px<e.price):break
            maker=self.book[other][px][0];_,_,q=self.orders[maker];f=min(q,rem)
            t={"ts_ns":e.ts_ns,"seq":e.seq,"maker":maker,"taker":e.id,"price":px,"qty":f,"aggressor":e.side}
            tr.append(t);self.trades.append(t);self.volume+=f;rem-=f
            if q==f:self.delete(maker)
            else:self.orders[maker]=(other,px,q-f)
        if rem:
            self.book[e.side].setdefault(e.price,deque()).append(e.id)
            self.orders[e.id]=(e.side,e.price,rem)
        return tr
    def digest(self):
        h=14695981039346656037
        for s in ("B","S"):
            for px in sorted(self.book[s]):
                for i in self.book[s][px]:
                    for v in (ord(s),px,i,self.orders[i][2]):
                        for b in v.to_bytes(8,"little",signed=False):
                            h=((h^b)*1099511628211)&((1<<64)-1)
        return str(h)

def generate(n=3000, seed=42, regime="balanced"):
    rng=random.Random(seed);ref=Reference();events=[];ts=0;mid=10000
    for i in range(1,n+1):
        # Markov-like synthetic liquidity regimes, NOT calibrated to an exchange.
        intensity={"balanced":1,"volatile":2.4,"thin":.6}[regime]
        ts+=max(1,int(rng.expovariate(intensity/30000)))
        if i%37==0:mid+=rng.choice([-2,-1,0,1,2])*(2 if regime=="volatile" else 1)
        cancel=.22 if regime=="balanced" else .33
        if ref.orders and rng.random()<cancel:
            id=rng.choice(list(ref.orders)); side,px,q=ref.orders[id];e=Event(ts,i,"C",side,id,0,0)
        else:
            side=rng.choice(["B","S"]); best_other=ref.best("S" if side=="B" else "B")
            crossing=.32 if regime=="volatile" else .2
            if best_other and rng.random()<crossing:px=best_other+(rng.randrange(0,3) if side=="B" else -rng.randrange(0,3))
            else:
                offset=rng.randint(1,10 if regime!="thin" else 25);px=mid-offset if side=="B" else mid+offset
            e=Event(ts,i,"A",side,i,max(1,px),rng.randint(1,20))
        ref.apply(e);events.append(e)
    return events

def run_engine(events,stride=None):
    if not ENGINE.is_file(): raise RuntimeError("C++ engine unavailable; run make")
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"events.csv";path.write_text(csv_text(events))
        cmd=[str(ENGINE),"replay",str(path),str(stride or max(1,len(events)//180))]
        result=subprocess.run(cmd,capture_output=True,text=True,timeout=25)
    if result.returncode:raise ValueError(result.stderr.strip() or "C++ replay failed")
    return json.loads(result.stdout)

def parity(events,result):
    ref=Reference()
    for e in events:ref.apply(e)
    s=result["summary"]
    checks={"digest":ref.digest()==s["digest"],"trades":ref.trades==result["trades"],"volume":ref.volume==s["volume"],"active":len(ref.orders)==s["active_orders"],"gaps":ref.gaps==s["gaps"],"rejected":ref.rejected==s["rejected"]}
    return {"passed":all(checks.values()),"checks":checks,"reference_digest":ref.digest()}

def decision_price(events,side,decision_ns):
    ref=Reference()
    for e in events:
        if e.ts_ns>decision_ns:break
        ref.apply(e)
    px=ref.best(side)
    return px or ref.best("S" if side=="B" else "B") or 10000

def shadow(events,side,limit,qty,decision_ns,latency_ns,extra_ahead=0):
    """Passive-only, non-impacting shadow. Arrival occurs after events at same timestamp.
    Visible L3 queue assumed FIFO. Same-price trades to later arrivals and trades through
    limit provide volume; no hidden/iceberg liquidity, partial cancel, or reaction modeling.
    Reject a marketable arrival rather than misrepresent it as passive execution.
    """
    arrival=decision_ns+latency_ns;ref=Reference();ahead=None;initial=0;filled=0
    first_fill=None;last_fill=None;status="arrived";fills=[];latent=extra_ahead
    def activate():
        nonlocal ahead,initial,status
        opposite=ref.best("S" if side=="B" else "B")
        if opposite and (limit>=opposite if side=="B" else limit<=opposite):
            status="marketable_at_arrival";ahead={};return
        ahead={i:ref.orders[i][2] for i in ref.book[side].get(limit,())}
        initial=sum(ahead.values())
    for e in events:
        if ahead is None and e.ts_ns>arrival:activate()
        if ahead is not None and status=="arrived":
            if e.type=="C":ahead.pop(e.id,None)
        trades=ref.apply(e)
        if ahead is None or status!="arrived" or filled>=qty:continue
        for t in trades:
            if t["aggressor"]==side:continue
            if t["maker"] in ahead:
                used=min(ahead[t["maker"]],t["qty"]);ahead[t["maker"]]-=used
                if ahead[t["maker"]]==0:del ahead[t["maker"]]
                available=t["qty"]-used
            else:available=t["qty"]
            eligible=t["price"]<=limit if side=="B" else t["price"]>=limit
            if eligible and not ahead and available:
                consumed=min(latent,available);latent-=consumed;available-=consumed
                if not available:continue
                f=min(qty-filled,available);filled+=f
                first_fill=first_fill if first_fill is not None else t["ts_ns"];last_fill=t["ts_ns"]
                fills.append({"ts_ns":t["ts_ns"],"qty":f,"price":limit})
                if filled==qty:break
    if ahead is None:status="outside_horizon"
    elif status=="arrived":status="filled" if filled==qty else "partial" if filled else "unfilled"
    return {"latency_ns":latency_ns,"arrival_ns":arrival,"queue_ahead":initial,"hypothetical_extra_ahead":extra_ahead,"filled_qty":filled,"fill_ratio":filled/qty,"status":status,"first_fill_ns":first_fill,"last_fill_ns":last_fill,"fills":fills}

def experiment(events,side="B",qty=12,latencies_us=(0,25,100,250,500),trials=16,seed=42,limit=None,decision_ns=None):
    decision_ns=decision_ns if decision_ns is not None else events[len(events)//5].ts_ns
    limit=limit if limit is not None else decision_price(events,side,decision_ns)
    scenarios=[shadow(events,side,limit,qty,decision_ns,int(us*1000)) for us in latencies_us]
    rng=random.Random(seed);base=max(1,latencies_us[len(latencies_us)//2]);jitter=[]
    for i in range(trials):
        delay=int(max(0,rng.gauss(base,max(1,base*.4)))*1000)
        jitter.append(shadow(events,side,limit,qty,decision_ns,delay))
    ratios=[r["fill_ratio"] for r in jitter]
    stress=[shadow(events,side,limit,qty,decision_ns,int(base*1000),extra) for extra in (0,qty,2*qty)]
    return {"decision_ns":decision_ns,"side":side,"limit":limit,"qty":qty,"scenarios":scenarios,"queue_stress":stress,"monte_carlo":{"trials":trials,"latency_center_us":base,"full_fill_fraction":sum(r==1 for r in ratios)/trials if trials else None,"mean_fill_ratio":statistics.mean(ratios) if ratios else None,"samples":[{"latency_us":r["latency_ns"]/1000,"fill_ratio":r["fill_ratio"],"status":r["status"]} for r in jitter]},"limitations":"Fixed observed event stream; passive shadow orders, no market impact or hidden liquidity. Monte Carlo varies arrival latency only, not market outcomes. Queue stress adds hypothetical ahead quantity; it is not an inference of hidden liquidity."}
