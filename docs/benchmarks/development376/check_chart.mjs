// Execute the portable chart in a minimal offline DOM and check labels against raw samples.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const read=name=>readFileSync(new URL(name, import.meta.url),"utf8")
const html=read("compare.html")
assert.doesNotMatch(html,/<script src=|<link |fetch\(/)
const payload=html.match(/<script id="timings" type="application\/json">(.+?)<\/script>/s)[1]
const records=JSON.parse(payload)
function element(){
  return {
    children:[], style:{},
    append(child){this.children.push(child)},
    replaceChildren(){this.children.length=0},
    setAttribute(k,v){this[k]=v},
    addEventListener(name,fn){this[name]=fn},
  }
}
const buttons=Array.from(html.matchAll(/<button data-key="(\w+)"/g),
  ([,key])=>Object.assign(element(),{dataset:{key}}))
assert.deepEqual(buttons.map(b=>b.dataset.key),["main","prior","plain","all"])
const tabs=Array.from(html.matchAll(/<button data-section="(\w+)"/g),
  ([,section])=>Object.assign(element(),{dataset:{section}}))
assert.deepEqual(tabs.map(t=>t.dataset.section),["overview","jwst","m13","bias","night"])
const nodes={
  "#timings":{textContent:payload},"#about":{},"#saved":element(),"#repeat":element(),
  "#run":Object.assign(element(),{value:"primary"}),
  section:element(),
}
const document={
  querySelector:key=>nodes[key],
  querySelectorAll:key=>key==="button[data-key]"?buttons:key==="button[data-section]"?tabs:[],
  createElement:tag=>Object.assign(element(),{tag}),
}
function mid(values){
  const sorted=values.toSorted?values.toSorted((a,b)=>a-b):[...values].sort((a,b)=>a-b)
  const i=sorted.length/2
  return (sorted[i-1]+sorted[i])/2
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:2000})
assert.equal(buttons[0]["aria-pressed"],"true")
const views={"overview":["jwst","stack","qc24"],"jwst":["jwst","jwst_copy","jwst_headers","flags","jwst_five"],"m13":["m13","m13_copy","m13_headers","stack"],"bias":["vv124","bias6","bias6_copy","mean6"],"night":["all24","all24_copy","qc24"]}
const labels={"stock":"Astropy","prior":"General FITS","plain":"Default getdata","current":"Rastropy · unsigned"}
const pairs={"main":["stock","current"],"prior":["prior","current"],"plain":["plain","current"],"all":["stock","prior","plain","current"]}
const keys=new Set(Object.values(views).flat())
assert.equal(keys.size,16)
assert.deepEqual(new Set(Object.keys(records)),keys)
const raw={}
for(const key of keys){
 const x=JSON.parse(read(key+".json"))
 const r=records[key]
 raw[key]={
   primary:x.samples,
   second:JSON.parse(read("second/"+key+".json")).samples,
   replica:JSON.parse(read("repeat/"+key+".json")).samples
 }
 assert.equal(r.rounds,48)
 assert.equal(r.rounds,x.samples.length)
 assert.equal(r.count,Object.keys(x.workers.stock.inputs).length)
 assert.equal(r.calls,key==="jwst_five"?75:r.count)
 const scale=["m13","m13_copy","m13_headers","stack"].includes(key)?1040*1392:
    key.startsWith("jwst")||key==="flags"?2048*64:4128*2080
 assert.equal(r.pixels,scale*r.calls)
 assert.equal(r.job,["flags","stack","mean6","qc24"].includes(key))
}
const time=t=>t>=1000?(t/1000).toFixed(3)+" s":t.toFixed(t<10?3:2)+" ms"
const safe=([,lo,hi])=>lo>=.95&&hi<=1.05
const percent=r=>{
 const d=(1-1/r)*100
 return (d<=-.05?"−":"")+Math.abs(d).toFixed(1)+"%"
}
let charts=0,bars=0
const runs=Array.from(html.matchAll(/<option value="(\w+)"/g),m=>m[1])
assert.deepEqual(runs,["primary","replica","second"])
for(const t of tabs)for(const b of buttons)for(const run of runs)for(let mask=0;mask<4;mask++){
 t.click()
 b.click()
 nodes["#run"].value=run
 nodes["#run"].change()
 for(const [key,bit] of [["saved",1],["repeat",2]]){
  const item=nodes["#"+key]
  item.checked=Boolean(mask&bit)
  item.change()
 }
 assert.equal(buttons.filter(x=>x["aria-pressed"]==="true").length,1)
 assert.equal(tabs.filter(x=>x["aria-pressed"]==="true").length,1)
 for(const active of [t,b])assert.equal(active["aria-pressed"],"true")
 const tasks=views[t.dataset.section]
 assert.equal(nodes.section.children.length,tasks.length)
 for(const [index,key] of tasks.entries()){
  const article=nodes.section.children[index]
  const group=run==="primary"?records[key]:{...records[key],...records[key][run]}
  const caption={primary:"Hosted run",replica:"Hosted repeat",second:"Second machine"}
  assert(nodes["#about"].textContent.startsWith(caption[run]))
  const ref=pairs[b.dataset.key]
  const methods=ref.flatMap(a=>mask&2?[a,a+"2"]:[a])
  const base=ref[0]
  const arm=name=>raw[key][run].map(r=>r.arms[name].wall/r.arms[name].batch)
  const ratio=(a,d)=>{const v=arm(d);return mid(arm(a).map((x,j)=>x/v[j]))}
  const max=Math.max(...methods.map(a=>mid(arm(a))))/1e6
  const lines=article.children.filter(e=>e.className?.startsWith("bar "))
  assert.equal(lines.length,methods.length)
  const head=article.children[0].children
  assert.equal(head[0].textContent,group.title)
  assert.equal(head[1].textContent,group.count+" "+group.unit+" · "+(group.pixels/1e6).toFixed(2)+" MP")
  const details=article.children.find(e=>e.tag==="details").children
  const text=details.map(d=>d.textContent).join("\n")
  const code=details.find(d=>d.tag==="pre").textContent
  assert(code.includes("rastropy.accelerate_fits_getdata(unsigned=True):"))
  assert.equal(code.includes("rastropy.accelerate_fits()"),ref.includes("prior"))
  assert.equal(code.includes("rastropy.accelerate_fits_getdata()"),ref.includes("plain"))
  assert.equal(code.includes("original = "),ref.includes("stock"))
  const operations=[...code.matchAll(/(?:original|general|default|accelerated) = (.+)/g)].map(m=>m[1])
  assert.equal(operations.length,ref.length)
  assert.equal(new Set(operations).size,1)
  assert(text.includes(group.detail))
  for(const [j,m] of methods.entries()){
    const e=lines[j], ms=mid(arm(m))/1e6
    const repeat=m.endsWith("2")
    assert.equal(e.children[0].textContent,repeat?"↳ Repeat":labels[m])
    assert.equal(group.times[m],ms)
    assert.equal(e.children[2].textContent,time(ms))
    const width=parseFloat(e.children[1].children[0].style.width)
    assert(Math.abs(width-100*ms/max)<1e-8)
    assert.equal(e.children[1].children[0].className.includes("dot"),width<1)
    bars++
    const value=e.children[3].textContent
    if(repeat){
      assert.equal(value,safe(group.checks[m.slice(0,-1)])?"Pass":"Failed")
      continue
    }
    assert.equal(group.checks[m][0],ratio(m,m+"2"))
    if(m===base){
      assert.equal(value,"Base")
      continue
    }
    const r=ratio(base,m)
    const result=group.scores[base+"-"+m]
    assert.equal(result.paired[0],r)
    assert.equal(result.stable,safe(group.checks[base])&&safe(group.checks[m]))
    assert.equal(value,!result.stable?"—":mask&1?percent(r):r.toFixed(2)+"×")
    assert(text.includes(labels[base]+" / "+labels[m]+" · "+(result.stable?r.toFixed(3)+"×":"withheld")))
  }
  charts++
 }
}
assert.equal(charts,912)
assert.equal(bars,3420)
console.log("Unsigned FITS · 240 settings,",charts,"comparisons,",bars,"bar lengths and time labels")
