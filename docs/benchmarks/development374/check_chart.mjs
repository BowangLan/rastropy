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
assert.deepEqual(buttons.map(b=>b.dataset.key),["api","strategy","one","all"])
const tabs=Array.from(html.matchAll(/<button data-section="(\w+)"/g),
  ([,section])=>Object.assign(element(),{dataset:{section}}))
assert.deepEqual(tabs.map(t=>t.dataset.section),["tasks","hubble","mission","pixels"])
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
 tasks:["jwst_first","jwst_pair","jwst_five"],
 hubble:["horse","hst_first","chips","wfc"],
 mission:["jwst_first","jwst_pair","jwst_five","jwst_headers","tess_first","tess_headers"],
 pixels:["tess_copy","flags","crop","m13","stack"]
}
const labels={
 stock:"Astropy · open",current:"Rastropy · open",prior:"Rastropy · FITS",
 single:"Astropy · getdata",direct:"Rastropy · getdata"
}
const refs={
 api:{stock:null,current:"stock",single:null,direct:"single"},
 strategy:{stock:null,single:"stock",current:null,direct:"current"},
 one:{stock:null,prior:"stock",current:"stock"},
 all:{stock:null,current:"stock",prior:"stock",single:"stock",direct:"stock"}
}
assert.deepEqual(Object.keys(records),[...views.hubble,...views.mission,...views.pixels])
const raw={}
for(const key of Object.keys(records)){
 const rows=raw[key]=JSON.parse(read(key+".json")).samples
 assert.equal(rows.length,50)
 assert.equal(records[key].rounds,50)
}
const time=t=>t>=1000?(t/1000).toFixed(3)+" s":t.toFixed(t<10?3:2)+" ms"
const safe=([,lo,hi])=>lo>=.95&&hi<=1.05
const percent=r=>{
 const delta=(1-1/r)*100
 return (delta<=-.05?"−":"")+Math.abs(delta).toFixed(1)+"%"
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
 for(const selected of [t,b])assert.equal(selected["aria-pressed"],"true")
 const tasks=views[t.dataset.section], ref=refs[b.dataset.key]
 const methods=Object.keys(ref).flatMap(a=>mask&2?[a,a+"2"]:[a])
 const main=nodes.section
 assert.equal(main.children.length,tasks.length)
 for(const [index,key] of tasks.entries()){
  const article=main.children[index]
  const group=records[key]
  const arm=name=>raw[key].map(r=>r.arms[name].wall/r.arms[name].batch)
  const ratio=(a,d)=>{const v=arm(d);return mid(arm(a).map((x,j)=>x/v[j]))}
  const max=Math.max(...methods.map(a=>mid(arm(a))))/1e6
  const lines=article.children.filter(e=>e.className?.startsWith("bar "))
  assert.equal(lines.length,methods.length)
  const head=article.children[0].children
  assert.equal(head[0].textContent,group.short)
  assert.equal(head[1].textContent,group.count+" "+group.unit+" · "+group.calls+(group.calls===1?" plane":" planes"))
  const details=article.children.find(e=>e.tag==="details").children
  const text=details.map(d=>d.textContent).join("\n")
  const code=details.find(d=>d.tag==="pre").textContent
  for(const s of ["fits","fits_getdata","fits_open"])assert(code.includes("with rt.accelerate_"+s+"():"))
  assert.equal(code.split("separate=True").length,3)
  const helper={crop:"crop_cube",stack:"sum_frames",flags:"flag_counts"}[key]||"planes"
  assert.equal(code.split(helper+"(paths").length,6)
  if(helper==="planes")assert(code.includes("paths, ("+group.indices.join(", ")+(group.indices.length===1?",":"")+")"))
  for(const [j,method] of methods.entries()){
    const e=lines[j], ms=mid(arm(method))/1e6
    const repeat=method.endsWith("2")
    assert.equal(e.className.split(" ")[1],method)
    assert.equal(e.children[0].textContent,repeat?"Repeat":labels[method])
    assert.equal(group.times[method],ms)
    assert.equal(e.children[2].textContent,time(ms))
    const width=parseFloat(e.children[1].children[0].style.width)
    assert(Math.abs(width-100*ms/max)<1e-8)
    bars++
    const value=e.children[3].textContent
    if(repeat){
      assert.equal(value,"Check")
      continue
    }
    const base=ref[method]
    assert.equal(group.checks[method][0],ratio(method,method+"2"))
    assert(text.includes(labels[method]+" / repeat"))
    if(base===null){
      assert.equal(value,"Base")
      continue
    }
    const r=ratio(base,method)
    const result=group.scores[base+"-"+method]
    assert.equal(result.paired[0],r)
    assert.equal(result.stable,safe(group.checks[base])&&safe(group.checks[method]))
    assert.equal(value,!result.stable?"—":mask&1?percent(r):r.toFixed(2)+"×")
    assert(text.includes(labels[base]+" / "+labels[method]+" · "+(result.stable?r.toFixed(3)+"×":"withheld")))
  }
  const explanation=article.children.find(e=>e.className==="summary").textContent
  assert.equal(explanation.includes("fall back"),["stack","m13"].includes(key))
  charts++
 }
}
assert.equal(charts,288)
assert.equal(bars,1728)
console.log(charts,"task displays,",bars,"bar lengths and labels verified")
