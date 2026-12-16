import json, os, subprocess, threading
from pathlib import Path
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from typing import Literal
from .research import ROOT, ENGINE, generate, parse_csv, csv_text, run_engine, parity, experiment

app=FastAPI(title="ChronosQ",version="1.0.0",description="Deterministic market replay and passive execution research. No live trading.")
app.mount("/assets", StaticFiles(directory=ROOT/"web"), name="assets")
slots=threading.BoundedSemaphore(2)

class ReplayRequest(BaseModel):
    count:int=Field(default=3000,ge=100,le=10000)
    seed:int=Field(default=42,ge=0,le=2**31-1)
    regime:Literal["balanced","volatile","thin"]="balanced"
    side:Literal["B","S"]="B"
    qty:int=Field(default=12,ge=1,le=100000)
    limit:int|None=Field(default=None,ge=1,le=10**9)
    decision_ns:int|None=Field(default=None,ge=0,le=10**15)
    latencies_us:list[int]=Field(default_factory=lambda:[0,25,100,250,500],min_length=1,max_length=10)
    trials:int=Field(default=16,ge=0,le=32)
    csv:str|None=Field(default=None,max_length=2_000_000)

@app.middleware("http")
async def max_body(request:Request,call_next):
    if request.method=="POST":
        try:
            if int(request.headers.get("content-length","0"))>2_100_000:return JSONResponse({"detail":"Request too large"},status_code=413)
        except ValueError:return JSONResponse({"detail":"Invalid Content-Length"},status_code=400)
    return await call_next(request)

@app.get("/")
def root():return FileResponse(ROOT/"web/index.html")
@app.get("/health")
def health():
    return JSONResponse({"status":"ok" if ENGINE.is_file() else "unavailable","engine":"C++20","research_only":True},status_code=200 if ENGINE.is_file() else 503)
@app.get("/api/sample")
def sample(count:int=1000,seed:int=42):
    if not 100<=count<=10000 or not 0<=seed<=2**31-1:raise HTTPException(422,"Invalid count or seed")
    return StreamingResponse(iter([csv_text(generate(count,seed))]),media_type="text/csv",headers={"Content-Disposition":"attachment; filename=chronosq_sample.csv"})
@app.post("/api/replay")
def replay(req:ReplayRequest):
    if any(not 0<=d<=1000000 for d in req.latencies_us):raise HTTPException(422,"Latency must be within 0–1,000,000 µs")
    if not slots.acquire(blocking=False):raise HTTPException(429,"Research engine busy; retry shortly")
    try:
        events=parse_csv(req.csv,10000) if req.csv is not None else generate(req.count,req.seed,req.regime)
        result=run_engine(events)
        check=parity(events,result)
        if not check["passed"]:raise HTTPException(500,"Reference parity failed")
        study=experiment(events,req.side,req.qty,req.latencies_us,req.trials,req.seed,req.limit,req.decision_ns)
        result["validation"]=check;result["experiment"]=study;result["source"]="uploaded CSV" if req.csv is not None else "synthetic events"
        # Preserve exact outcome and total trade count; UI only needs last 100 trades.
        result["trades"]=result["trades"][-100:]
        return result
    except (ValueError,OverflowError) as exc:raise HTTPException(422,str(exc))
    except (subprocess.TimeoutExpired,RuntimeError) as exc:raise HTTPException(503,str(exc))
    finally:slots.release()

@app.get("/api/benchmark")
def benchmark(count:int=100000):
    if not 1000<=count<=200000:raise HTTPException(422,"Count must be in [1,000, 200,000]")
    if not slots.acquire(blocking=False):raise HTTPException(429,"Research engine busy")
    try:
        p=subprocess.run([str(ENGINE),"bench",str(count)],capture_output=True,text=True,timeout=25)
        if p.returncode:raise HTTPException(500,"Benchmark failed")
        return json.loads(p.stdout)
    except (OSError,subprocess.TimeoutExpired):raise HTTPException(503,"Engine unavailable")
    finally:slots.release()
