"use strict";
const $ = id => document.getElementById(id);
const fmt = n => Number(n).toLocaleString("en-US", {maximumFractionDigits: 1});
const pct = n => n == null ? "—" : (100*n).toFixed(1) + "%";
const compact = n => n >= 1e6 ? (n/1e6).toFixed(2)+"M" : n >= 1e3 ? (n/1e3).toFixed(1)+"K" : fmt(n);
const palette = {bid:"#146b58",ask:"#b25243",neutral:"#65736b",grid:"#e6ebe5",line:"#b6c2b7",accent:"#647d65"};
let current = null, resizeTimer, playTimer, cursor = 0, marketGeometry = null;
function set(id,value){$(id).textContent=value;}
function error(msg){$("error").hidden=!msg;set("error",msg||"");}
async function json(url,opts){const r=await fetch(url,opts);const d=await r.json();if(!r.ok)throw new Error(typeof d.detail==="string"?d.detail:JSON.stringify(d.detail));return d;}
function rows(id,data){
  const tbody=$(id);tbody.replaceChildren();
  for(const row of data){const tr=document.createElement("tr");for(const cell of row){const td=document.createElement("td");td.textContent=cell;tr.append(td);}tbody.append(tr);}
}
function graph(id,series,{yMin=null,yMax=null,xLabel="",yLabel="",scatter=false,step=false,marker=null,band=false}={}){
  const c=$(id),w=c.clientWidth,h=c.clientHeight,dpr=Math.min(window.devicePixelRatio||1,2);
  if(w<10||h<10)return null;
  c.width=Math.round(w*dpr);c.height=Math.round(h*dpr);const ctx=c.getContext("2d");ctx.scale(dpr,dpr);
  const pad={l:55,r:18,t:19,b:35},pw=Math.max(1,w-pad.l-pad.r),ph=Math.max(1,h-pad.t-pad.b);
  const pts=series.flatMap(s=>s.data).filter(p=>Number.isFinite(p[0])&&Number.isFinite(p[1]));
  ctx.font="10px 'DM Mono', monospace";ctx.fillStyle=palette.neutral;
  if(!pts.length){ctx.fillText("No observations",20,28);return null;}
  let xmin=Math.min(...pts.map(p=>p[0])),xmax=Math.max(...pts.map(p=>p[0])),ymin=yMin??Math.min(...pts.map(p=>p[1])),ymax=yMax??Math.max(...pts.map(p=>p[1]));
  if(xmax===xmin)xmax=xmin+1;
  if(ymax===ymin){ymin-=1;ymax+=1;}
  if(yMin===null&&yMax===null){let spread=ymax-ymin;const padding=Math.max(1,spread*.085);ymin=Math.floor(ymin-padding);ymax=Math.ceil(ymax+padding);}
  const X=x=>pad.l+(x-xmin)/(xmax-xmin)*pw,Y=y=>pad.t+(ymax-y)/(ymax-ymin)*ph;
  ctx.strokeStyle=palette.grid;ctx.lineWidth=1;
  for(let i=0;i<=4;i++){
    let y=ymin+(ymax-ymin)*i/4,py=Y(y);ctx.beginPath();ctx.moveTo(pad.l,py);ctx.lineTo(w-pad.r,py);ctx.stroke();
    ctx.fillStyle=palette.neutral;ctx.textAlign="right";ctx.fillText(fmt(y),pad.l-9,py+3);
    let x=xmin+(xmax-xmin)*i/4;ctx.textAlign="center";ctx.fillText(fmt(x),X(x),h-18);
  }
  ctx.textAlign="left";if(yLabel)ctx.fillText(yLabel,5,10);ctx.textAlign="right";ctx.fillText(xLabel,w-pad.r,h-3);
  ctx.save();ctx.beginPath();ctx.rect(pad.l,pad.t,pw,ph);ctx.clip();
  if(band&&series.length===2){
    const a=series[0].data,b=series[1].data;let run=[];
    const fillRun=()=>{if(run.length<2){run=[];return;}ctx.beginPath();ctx.moveTo(X(run[0][0]),Y(run[0][1]));for(let i=1;i<run.length;i++){ctx.lineTo(X(run[i][0]),Y(run[i-1][1]));ctx.lineTo(X(run[i][0]),Y(run[i][1]));}
      for(let i=run.length-1;i>=0;i--){ctx.lineTo(X(run[i][0]),Y(run[i][2]));if(i)ctx.lineTo(X(run[i][0]),Y(run[i-1][2]));}ctx.closePath();ctx.fillStyle="#dcebe2b0";ctx.fill();run=[];};
    for(let i=0;i<a.length;i++){if(Number.isFinite(a[i][1])&&Number.isFinite(b[i][1]))run.push([a[i][0],a[i][1],b[i][1]]);else fillRun();}fillRun();
  }
  for(const s of series){
    ctx.strokeStyle=s.color;ctx.fillStyle=s.color;ctx.lineWidth=1.65;ctx.lineJoin="round";ctx.lineCap="round";let previous=null;ctx.beginPath();
    for(const [x,y] of s.data){if(!Number.isFinite(y)){previous=null;continue;}
      if(scatter){ctx.moveTo(X(x)+3,Y(y));ctx.arc(X(x),Y(y),3,0,Math.PI*2);}
      else if(previous===null)ctx.moveTo(X(x),Y(y));
      else{if(step)ctx.lineTo(X(x),Y(previous[1]));ctx.lineTo(X(x),Y(y));}
      previous=[x,y];
    }scatter?ctx.fill():ctx.stroke();
    // Make single observations and individual scenario values discoverable.
    if(!scatter&&!step){for(const [x,y] of s.data)if(Number.isFinite(y)){ctx.beginPath();ctx.arc(X(x),Y(y),3,0,Math.PI*2);ctx.fill();}}
  }
  if(marker!==null&&Number.isFinite(marker)){
    const px=X(marker);ctx.strokeStyle="#698071";ctx.setLineDash([4,4]);ctx.beginPath();ctx.moveTo(px,pad.t);ctx.lineTo(px,pad.t+ph);ctx.stroke();ctx.setLineDash([]);
    for(const s of series){const point=s.data.find(p=>p[0]===marker);if(point&&Number.isFinite(point[1])){ctx.fillStyle=s.color;ctx.beginPath();ctx.arc(px,Y(point[1]),3.5,0,Math.PI*2);ctx.fill();}}
  }
  ctx.restore();
  return {xmin,xmax,pad,pw};
}
function priceGraph(){
  if(!current)return;
  const snap=current.snapshots,first=snap[0]?.ts_ns||0;
  marketGeometry=graph("priceChart",[{color:palette.bid,data:snap.map(s=>[(s.ts_ns-first)/1e6,s.bid||NaN])},{color:palette.ask,data:snap.map(s=>[(s.ts_ns-first)/1e6,s.ask||NaN])}],{xLabel:"Elapsed replay time (ms)",yLabel:"Ticks",step:true,band:true,marker:snap[cursor]?(snap[cursor].ts_ns-first)/1e6:null});
}
function drawBook(i){
  const f=current?.snapshots[i];if(!f)return;
  const first=current.snapshots[0].ts_ns,dt=(f.ts_ns-first)/1e6;
  set("frame","SEQ "+fmt(f.seq));set("quoteTime",fmt(dt)+" ms");set("bestBid",f.bid?fmt(f.bid):"—");set("bestAsk",f.ask?fmt(f.ask):"—");
  const spread=f.bid&&f.ask?fmt(f.ask-f.bid):"—";set("spreadQuote",spread);set("spread",spread==="—"?"One-sided":spread+" tick"+(spread==="1"?"":"s"));
  const max=Math.max(1,...f.bids.map(v=>v[1]),...f.asks.map(v=>v[1]));
  for(const [id,side] of [["bids","bid"],["asks","ask"]]){
    const el=$(id);el.replaceChildren();
    for(const [p,q] of f[id]){const a=document.createElement("div");a.className="level "+side;const bar=document.createElement("i");bar.style.width=(q/max*100)+"%";let x=document.createElement("span"),y=document.createElement("span");x.textContent=fmt(p);y.textContent=fmt(q);a.append(bar,x,y);el.append(a);}
    if(!f[id].length){const p=document.createElement("p");p.className="muted";p.textContent="Empty";el.append(p);}
  }
}
function selectFrame(i){
  if(!current?.snapshots.length)return;
  cursor=Math.max(0,Math.min(current.snapshots.length-1,i));$("cursor").value=cursor;
  $("prev").disabled=cursor===0;$("next").disabled=cursor===current.snapshots.length-1;
  drawBook(cursor);priceGraph();
}
function stopPlay(){if(playTimer)clearInterval(playTimer);playTimer=null;$("play").textContent="▶";$("play").setAttribute("aria-label","Play replay");}
function togglePlay(){
  if(playTimer){stopPlay();return;}if(!current?.snapshots.length)return;
  if(cursor===current.snapshots.length-1)selectFrame(0);
  $("play").textContent="Ⅱ";$("play").setAttribute("aria-label","Pause replay");
  playTimer=setInterval(()=>{if(cursor>=current.snapshots.length-1){stopPlay();return;}selectFrame(cursor+1);},100);
}
function researchGraphs(){
  const e=current.experiment;
  graph("fillChart",[{color:palette.bid,data:[...e.scenarios].sort((a,b)=>a.latency_ns-b.latency_ns).map(s=>[s.latency_ns/1000,s.fill_ratio*100])}],{yMin:0,yMax:100,xLabel:"Arrival delay (µs)",yLabel:"% fill"});
  graph("scatterChart",[{color:palette.accent,data:e.monte_carlo.samples.map(s=>[s.latency_us,s.fill_ratio*100])}],{yMin:0,yMax:100,xLabel:"Sampled latency (µs)",yLabel:"% fill",scatter:true});
}
function render(d){
  stopPlay();current=d;const s=d.summary,e=d.experiment;
  set("events",fmt(s.events));set("trades",fmt(s.trades));set("volume",fmt(s.volume)+" units matched");set("rate",compact(s.events_per_second));$("rate").title=fmt(s.events_per_second)+" events/s";
  set("p99",fmt(s.p99_ns)+" ns");set("p50","P50 "+fmt(s.p50_ns)+" · P99.9 "+fmt(s.p999_ns)+" ns");set("sourceLabel",d.source);
  set("validation",d.validation.passed?"✓ Reference parity passed":"Reference mismatch");$("validation").className="pill "+(d.validation.passed?"ok":"");
  set("lastRun","Last run "+new Date().toLocaleTimeString([], {hour:"2-digit",minute:"2-digit",second:"2-digit"}));
  $("cursor").disabled=!d.snapshots.length;$("cursor").max=Math.max(0,d.snapshots.length-1);$("play").disabled=!d.snapshots.length;selectFrame(d.snapshots.length-1);
  researchGraphs();set("orderLabel",(e.side==="B"?"Buy":"Sell")+" "+fmt(e.qty)+" @ "+fmt(e.limit)+" ticks");set("fullFill",pct(e.monte_carlo.full_fill_fraction));set("meanFill",pct(e.monte_carlo.mean_fill_ratio));set("limitation",e.limitations);
  rows("queueStress",e.queue_stress.map(x=>[fmt(x.hypothetical_extra_ahead),fmt(x.filled_qty),pct(x.fill_ratio)]));
  rows("scenarios",e.scenarios.map(x=>[fmt(x.latency_ns/1000),fmt(x.queue_ahead),fmt(x.filled_qty),x.status.replaceAll("_"," ")]));
  rows("tradeRows",d.trades.slice().reverse().map(t=>[t.seq,t.aggressor==="B"?"Buy":"Sell",t.price,t.qty,t.maker,t.taker]));
  $("checks").replaceChildren();
  for(const [k,v] of Object.entries(d.validation.checks)){let x=document.createElement("div");x.className=v?"check":"check bad";x.textContent=(v?"✓ ":"✗ ")+k.replaceAll("_"," ");$("checks").append(x);}
  set("digest","Book digest: "+s.digest+" · gaps: "+s.gaps+" · rejected: "+s.rejected);$("download").disabled=false;
}
$("source").onchange=()=>{const csv=$("source").value==="csv";$("fileGroup").hidden=!csv;$("syntheticGroup").hidden=csv;};
$("cursor").oninput=()=>{stopPlay();selectFrame(+$("cursor").value);};
$("prev").onclick=()=>{stopPlay();selectFrame(cursor-1);};
$("next").onclick=()=>{stopPlay();selectFrame(cursor+1);};
$("play").onclick=togglePlay;
$("priceChart").onpointermove=ev=>{
  if(!current||!marketGeometry)return;
  const rect=$("priceChart").getBoundingClientRect(),x=ev.clientX-rect.left,g=marketGeometry;
  if(x<g.pad.l||x>g.pad.l+g.pw){$("chartTooltip").hidden=true;return;}
  const t=g.xmin+(x-g.pad.l)/g.pw*(g.xmax-g.xmin),start=current.snapshots[0].ts_ns;
  let nearest=0,dist=Infinity;for(let i=0;i<current.snapshots.length;i++){const d=Math.abs((current.snapshots[i].ts_ns-start)/1e6-t);if(d<dist){dist=d;nearest=i;}}
  const f=current.snapshots[nearest],tip=$("chartTooltip");tip.hidden=false;tip.textContent=fmt((f.ts_ns-start)/1e6)+" ms\nBid  "+(f.bid?fmt(f.bid):"—")+"\nAsk  "+(f.ask?fmt(f.ask):"—");
  tip.style.left=Math.max(8,Math.min(rect.width-tip.offsetWidth-12,x+15))+"px";
  $("priceChart").dataset.hoverIndex=nearest;
};
$("priceChart").onpointerleave=()=>{$("chartTooltip").hidden=true;};
$("priceChart").onclick=()=>{if($("priceChart").dataset.hoverIndex!==undefined){stopPlay();selectFrame(+$("priceChart").dataset.hoverIndex);}};
$("config").onsubmit=async ev=>{
  ev.preventDefault();stopPlay();error("");const btn=$("run");btn.disabled=true;btn.textContent="Running experiment…";
  try{
    let req={count:+$("count").value,seed:+$("seed").value,regime:$("regime").value,side:$("side").value,qty:+$("qty").value,limit:$("limit").value?+$("limit").value:null,latencies_us:$("delays").value.split(",").map(s=>s.trim()===""?NaN:Number(s.trim())),trials:+$("trials").value};
    if(req.latencies_us.some(n=>!Number.isInteger(n)||n<0))throw new Error("Use comma-separated nonnegative integer delays.");
    if($("source").value==="csv"){const f=$("file").files[0];if(!f)throw new Error("Choose a CSV file.");if(f.size>2000000)throw new Error("CSV exceeds 2 MB.");req.csv=await f.text();}
    render(await json("/api/replay",{method:"POST",headers:{"Content-Type":"application/json"},body:JSON.stringify(req)}));
  }catch(e){error(e.message);}finally{btn.disabled=false;btn.textContent="Run experiment →";}
};
$("benchmark").onclick=async()=>{
  error("");const b=$("benchmark");b.disabled=true;b.textContent="Benchmark running…";
  try{
    const r=await json("/api/benchmark?count=100000"),m=Math.max(r.serial_events_per_second,r.pipeline_events_per_second),target=$("benchResults");target.replaceChildren();
    for(const [label,val] of [["Serial",r.serial_events_per_second],["SPSC pipeline",r.pipeline_events_per_second]]){
      const row=document.createElement("div");row.className="benchrow";let t=document.createElement("span"),v=document.createElement("strong"),bar=document.createElement("div"),fill=document.createElement("i");t.textContent=label;v.textContent=fmt(val)+" events/s";bar.className="bar";fill.style.width=(val/m*100)+"%";bar.append(fill);row.append(t,v,bar);target.append(row);
    }
    const note=document.createElement("p");note.className="fine";note.textContent="Identical final book and trade totals: "+(r.identical?"yes":"no")+". Pipeline timing includes transfer overhead.";target.append(note);$("diagnostics").scrollIntoView({behavior:"smooth",block:"start"});
  }catch(e){error(e.message);}finally{b.disabled=false;b.textContent="Run core benchmark ↗";}
};
$("download").onclick=()=>{if(!current)return;const url=URL.createObjectURL(new Blob([JSON.stringify(current,null,2)],{type:"application/json"})),a=document.createElement("a");a.href=url;a.download="chronosq-research.json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);};
const links=[...document.querySelectorAll("[data-nav]")];
function activeNav(){let selected=links[0];for(const link of links){const el=$(link.dataset.nav);if(el.getBoundingClientRect().top<=150)selected=link;}for(const link of links){link.classList.toggle("active",link===selected);if(link===selected)link.setAttribute("aria-current","location");else link.removeAttribute("aria-current");}}
window.addEventListener("scroll",activeNav,{passive:true});
window.addEventListener("resize",()=>{clearTimeout(resizeTimer);resizeTimer=setTimeout(()=>{if(current){priceGraph();researchGraphs();}},100);});
if(document.fonts)document.fonts.ready.then(()=>{if(current){priceGraph();researchGraphs();}});
json("/health").then(()=>{set("engineState","Engine online");$("engineState").className="engine-status ok";$("config").requestSubmit();}).catch(()=>{set("engineState","Engine offline");$("engineState").className="engine-status bad";error("The C++ engine is offline. Check the server before running a replay.");});
