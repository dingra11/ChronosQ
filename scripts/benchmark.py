#!/usr/bin/env python3
"""Run reproducible local benchmarks; output measurements with host context."""
import argparse, json, platform, statistics, subprocess, sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from chronosq.research import ENGINE, generate, run_engine, parity
p=argparse.ArgumentParser();p.add_argument("--events",type=int,default=100000);p.add_argument("--repeats",type=int,default=5);p.add_argument("--out",default="docs/benchmark.json");a=p.parse_args()
assert 1<=a.events<=1000000 and 1<=a.repeats<=30
runs=[json.loads(subprocess.check_output([str(ENGINE),"bench",str(a.events)],text=True)) for _ in range(a.repeats)]
feed=generate(3000,42,"balanced");r=run_engine(feed)
cpu="unknown"
try:
    cpu=next(x.split(":",1)[1].strip() for x in Path("/proc/cpuinfo").read_text().splitlines() if x.startswith("model name"))
except (OSError,StopIteration):pass
out={"host":{"platform":platform.platform(),"cpu":cpu,"python":platform.python_version(),"compiler":subprocess.check_output(["g++","--version"],text=True).splitlines()[0]},"build_flags":"-std=c++20 -O3 -Wall -Wextra -Wpedantic -pthread (Makefile defaults; verify if overridden)","method":"In-process serial vs bounded SPSC pipeline; matching only, includes pipeline handoff/thread creation, not network/API latency. Unpinned CPU; noisy shared environment.","events":a.events,"repeats":a.repeats,"serial_median_events_per_second":statistics.median(x["serial_events_per_second"] for x in runs),"spsc_median_events_per_second":statistics.median(x["pipeline_events_per_second"] for x in runs),"runs":runs,"replay":{"summary":r["summary"],"validation":parity(feed,r),"feed":"balanced synthetic, seed=42, 3000 events","timing_note":"Per-event apply timings include timer overhead, not parsing, IO or API."}}
Path(a.out).parent.mkdir(parents=True,exist_ok=True);Path(a.out).write_text(json.dumps(out,indent=2)+"\n");print(json.dumps(out,indent=2))
