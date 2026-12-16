/* Browser-independent DOM-contract smoke test: actual fetch + stubbed canvas.
   This does not replace browser layout and pointer testing. Requires Node 18+. */
const fs=require("node:fs"),vm=require("node:vm"),assert=require("node:assert/strict");
const html=fs.readFileSync("web/index.html","utf8"),source=fs.readFileSync("web/app.js","utf8");
const ids=[...html.matchAll(/\bid="([^"]+)"/g)].map(m=>m[1]);
assert.equal(ids.length,new Set(ids).size,"Duplicate HTML IDs");
const noop=()=>{};
function element(id=""){
  return {id,value:"",textContent:"",hidden:false,disabled:false,children:[],style:{},dataset:{},clientWidth:620,clientHeight:240,offsetWidth:110,max:0,
    classList:{toggle:noop},setAttribute:noop,removeAttribute:noop,append(...els){this.children.push(...els)},replaceChildren(){this.children=[];},getBoundingClientRect(){return {left:0,top:0,width:620}},
    getContext(){return new Proxy({},{get:(target,key)=>target[key]??noop,set:(target,key,value)=>(target[key]=value,true)})},scrollIntoView:noop,click:noop};
}
const nodes=Object.fromEntries(ids.map(id=>[id,element(id)]));
for(const [k,v] of Object.entries({source:"synthetic",regime:"balanced",count:"1000",seed:"42",side:"B",qty:"12",limit:"",delays:"0,25,100,250,500",trials:"4"}))nodes[k].value=v;
let pending;nodes.config.requestSubmit=()=>{pending=nodes.config.onsubmit({preventDefault:noop})};
const document={getElementById(id){assert.ok(nodes[id],"Missing DOM ID: "+id);return nodes[id]},createElement:()=>element(),querySelectorAll(){return ["replay","execution","diagnostics","trades-section"].map(nav=>({...element(),dataset:{nav}}))},fonts:{ready:Promise.resolve()}};
const base=process.env.CHRONOSQ_URL||"http://127.0.0.1:8765",ctx={document,window:{devicePixelRatio:1,addEventListener:noop},fetch:(u,o)=>fetch(base+u,o),console,setTimeout,clearTimeout,setInterval,clearInterval,URL,Blob,Math,Date};
vm.createContext(ctx);vm.runInContext(source,ctx);
(async()=>{
  for(let i=0;i<200&&!pending;i++)await new Promise(r=>setTimeout(r,20));
  assert.ok(pending,"Auto replay did not start");await pending;
  assert.equal(nodes.validation.textContent,"✓ Reference parity passed");assert.equal(nodes.events.textContent,"1,000");assert.ok(nodes.tradeRows.children.length>0);assert.ok(nodes.queueStress.children.length>0);
  nodes.cursor.value="0";nodes.cursor.oninput();assert.equal(nodes.prev.disabled,true);nodes.next.onclick();assert.equal(nodes.prev.disabled,false);nodes.play.onclick();await new Promise(r=>setTimeout(r,130));nodes.play.onclick();
  await nodes.benchmark.onclick();assert.ok(nodes.benchResults.children.length>=2);
  nodes.source.value="csv";nodes.source.onchange();assert.equal(nodes.fileGroup.hidden,false);assert.equal(nodes.syntheticGroup.hidden,true);
  console.log("UI contract smoke passed: auto replay, data rendering, chart calls, step/play controls, benchmark, source selection.");
})().catch(e=>{console.error(e);process.exitCode=1});
