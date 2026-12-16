"""Run against an already-started server, without extra test dependencies."""
import json, os, urllib.request, urllib.error
BASE=os.getenv("CHRONOSQ_URL","http://127.0.0.1:8765")
def get(path):return urllib.request.urlopen(BASE+path,timeout=35)
def post(body):
    req=urllib.request.Request(BASE+"/api/replay",json.dumps(body).encode(),{"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(req,timeout=35))
assert json.load(get("/health"))["status"]=="ok"
assert b"ChronosQ" in get("/").read()
d=post({"count":1200,"seed":42,"trials":4})
assert d["validation"]["passed"] and d["summary"]["events"]==1200
assert len(d["experiment"]["scenarios"])==5
feed=get("/api/sample?count=500").read().decode()
d=post({"csv":feed,"trials":0})
assert d["source"]=="uploaded CSV" and d["summary"]["events"]==500
assert json.load(get("/api/benchmark?count=10000"))["identical"]
try:post({"csv":"bad"});raise AssertionError("invalid CSV accepted")
except urllib.error.HTTPError as e:assert e.code==422
print("HTTP smoke passed: health, UI, synthetic replay, CSV replay, benchmark, validation")
