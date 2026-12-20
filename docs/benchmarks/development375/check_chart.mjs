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
assert.deepEqual(buttons.map(b=>b.dataset.key),["main","manual","parts","all"])
const tabs=Array.from(html.matchAll(/<button data-section="(\w+)"/g),
  ([,section])=>Object.assign(element(),{dataset:{section}}))
assert.deepEqual(tabs.map(t=>t.dataset.section),["bias","integer","float","jobs","mixed"])
const nodes={
  "#timings":{textContent:payload},"#about":{},"#saved":element(),"#repeat":element(),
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
const views={
 bias:["bias6","sheet_bias6","each6","sheet_each6"],
 integer:["horse","vv124","flat3","dark3","bias6","each6"],
 float:["hst","hst_masked","tess","tess_cube"],
 jobs:["sheet_vv124","sheet_bias6","sheet_each6","sheet_tess","sheet_all24","sheet_each24"],
 mixed:["all24","sheet_all24","each24","sheet_each24"]
}
const labels={
 stock:"Astropy",manual:"NumPy slice",current:"Rastropy · ZScale",prior:"Rastropy · FITS",combo:"Rastropy · both"
}
const keys=new Set(Object.values(views).flat())
assert.equal(keys.size,18)
assert.deepEqual(new Set(Object.keys(records)),keys)
const raw={}
for(const key of keys){
 const x=JSON.parse(read(key+".json"))
 const r=records[key]
 raw[key]=x.samples
 assert.equal(r.rounds,key.startsWith("sheet_")?40:48)
 assert.equal(r.sheet,key.startsWith("sheet_"))
 assert.equal(r.rounds,x.samples.length)
 assert.equal(r.png,x.answer.png?.size??null)
 assert.equal(r.pixels,r.shape.reduce((a,b)=>a*b))
 assert.equal(r.valid,r.pixels-(key==="hst_masked"?481126:0))
 assert.equal(r.calls,key.includes("each")?r.count:1)
}
const time=t=>t>=1000?(t/1000).toFixed(3)+" s":t.toFixed(t<10?3:2)+" ms"
const safe=([,lo,hi])=>lo>=.95&&hi<=1.05
const percent=r=>{
 const d=(1-1/r)*100
 return (d<=-.05?"−":"")+Math.abs(d).toFixed(1)+"%"
}
function selected(key,sheet){
 if(key==="main")return ["stock",sheet?"combo":"current"]
 if(key==="manual")return ["manual","current"]
 const v=sheet?["stock","manual","current","prior","combo"]:["stock","manual","current"]
 return key==="all"?v:v.filter(k=>k!=="manual")
}
let charts=0,bars=0
for(const t of tabs)for(const b of buttons)for(let mask=0;mask<4;mask++){
 t.click()
 b.click()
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
  const group=records[key]
  const ref=selected(b.dataset.key,group.sheet)
  const methods=ref.flatMap(a=>mask&2?[a,a+"2"]:[a])
  const base=ref[0]
  const arm=name=>raw[key].map(r=>r.arms[name].wall/r.arms[name].batch)
  const ratio=(a,d)=>{const v=arm(d);return mid(arm(a).map((x,j)=>x/v[j]))}
  const max=Math.max(...methods.map(a=>mid(arm(a))))/1e6
  const lines=article.children.filter(e=>e.className==="bar")
  assert.equal(lines.length,methods.length)
  const head=article.children[0].children
  if(["bias","mixed"].includes(t.dataset.section)){
   assert(head[0].textContent.endsWith(group.sheet?"FITS to PNG":"In memory"))
   assert(head[0].textContent.startsWith(group.calls===1?"One shared":group.calls+" separate"))
  }else assert.equal(head[0].textContent,group.title)
  assert(head[1].textContent.endsWith(group.rounds+" rounds"))
  const details=article.children.find(e=>e.tag==="details").children
  const text=details.map(d=>d.textContent).join("\n")
  const code=details.find(d=>d.tag==="pre").textContent
  assert(code.includes("rastropy.accelerate_image_limits():"))
  assert.equal(code.includes("rastropy.accelerate_fits()"),group.sheet)
  assert.equal(code.split(group.sheet?"sheet(paths, next(outputs)":".get_limits(").length,3)
  assert.equal(code.split("original = ")[1].split("\n")[0],code.split("accelerated = ")[1])
  assert(text.includes(group.detail))
  assert(text.includes(group.valid.toLocaleString("en-US")+" valid pixels"))
  assert.equal(text.includes("Adding ZScale to the FITS scope"),group.sheet)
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
      assert.equal(value,"Baseline")
      continue
    }
    const r=ratio(base,m)
    const result=group.scores[base+"-"+m]
    assert.equal(result.paired[0],r)
    assert.equal(result.stable,safe(group.checks[base])&&safe(group.checks[m]))
    assert.equal(value,!result.stable?"—":mask&1?percent(r):r.toFixed(2)+"×")
    assert(text.includes(labels[m]+" vs. "+labels[base]+" · "+(result.stable?value:"withheld")))
  }
  charts++
 }
}
assert.equal(charts,384)
console.log("ZScale · 80 settings,",charts,"comparisons,",bars,"bar lengths and time labels")
