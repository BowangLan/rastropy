// Execute the portable chart in a minimal offline DOM and check labels against raw samples.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

import {resolve} from "node:path"
const folder = resolve(process.argv[2])
const read=name=>readFileSync(resolve(folder,name),"utf8")
const html=read("compare.html")
assert.doesNotMatch(html,/<script src=|<link |fetch\(/)
const payload=html.match(/<script id="timings" type="application\/json">(.+?)<\/script>/s)[1]
const {rows,views,pairs,names}=JSON.parse(payload)
function element(){
  return {
    children:[], style:{}, isConnected:true,
    append(child){this.children.push(child)},
    replaceChildren(){this.children.length=0},
    setAttribute(k,v){this[k]=v},
    addEventListener(name,fn){this[name]=fn},
  }
}
const buttons=Array.from(html.matchAll(/<button data-view="(\w+)"/g),
 ([,view])=>Object.assign(element(),{dataset:{view}}))
assert.deepEqual(buttons.map(b=>b.dataset.view),views.map(v=>v.id))
const nodes={
 "#timings":{textContent:payload},"#intro":{},"#counts":{},"#saved":element(),
 "#repeats":element(),"#order":Object.assign(element(),{value:"selected"}),
 section:element(),
}
if(pairs.length>1)nodes["#pair"]=Object.assign(element(),{value:pairs[0].id})
const document={
 querySelector:key=>nodes[key],
 querySelectorAll:key=>key==="[data-view]"?buttons:[],
 createElement:tag=>Object.assign(element(),{tag}),
}
const med=v=>{
 const s=[...v].sort((a,b)=>a-b)
 assert.equal(s.length%2,0)
 return (s[s.length/2-1]+s[s.length/2])/2
}
const safe=c=>c[1]>=.95&&c[2]<=1.05
const time=x=>x>=1000?(x/1000).toFixed(3)+" s":x.toFixed(x<10?3:2)+" ms"
const raw={}
const selected=new Set(views.flatMap(v=>v.keys))
assert.deepEqual(new Set(Object.keys(rows)),selected)
const scalars=rows.angles!==undefined
const common=!scalars&&rows.scalar!==undefined
assert.equal(selected.size,scalars?13:common?12:8)
assert.equal(views[0].keys.length,scalars?13:common?11:8)
if(common){
 assert(!views[0].keys.includes("collect"))
 assert.equal(views.at(-1).keys.at(-1),"collect")
}
for(const key of selected){
 const data=JSON.parse(read(key+".json"))
 assert.equal(data.tier,key)
 assert.equal(rows[key].rounds,data.samples.length)
 assert.equal(data.samples.length,common?48:rows[key].rounds)
 raw[key]=data.samples
}
function testScore(q,s,a,b,v,w){
 const ratio=med(v.map((x,i)=>x/w[i]))
 assert.equal(s.paired[0],ratio)
 assert.equal(s.stable,safe(q.checks[a])&&safe(q.checks[b]))
 const [,lo,hi]=s.paired
 const decision=!s.stable?"Unstable":ratio>1.05&&lo>1?"Faster":ratio<.95&&hi<1?"Slower":"Inconclusive"
 assert.equal(s.decision,decision)
 assert.equal(s.hundred,s.stable&&lo>=100)
 return ratio
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:2000})
assert(nodes.section.children[0].children[2].open)
let states=0,charts=0,bars=0
const childrenWith=(node,cls)=>node.children.filter(el=>(el.className||"").split(" ").includes(cls))
for(const [j,view] of views.entries())for(const pair of pairs){
 const [a,b]=pair.methods
 if(nodes["#pair"]){
   nodes["#pair"].value=pair.id
   nodes["#pair"].change()
 }
 buttons[j].click()
 assert.equal(buttons.filter(t=>t["aria-pressed"]==="true").length,1)
 assert.equal(buttons[j]["aria-pressed"],"true")
 for(const order of ["selected","speed","cost"])for(let mask=0;mask<4;mask++){
   nodes["#order"].value=order
   nodes["#order"].change()
   for(const [id,bit] of [["saved",1],["repeats",2]]){
     const node=nodes["#"+id]
     node.checked=Boolean(mask&bit)
     node.change()
   }
   let faster=0,slower=0,held=0,last=Infinity
   const seen=new Set()
   assert.equal(nodes.section.children.length,view.keys.length)
   for(const [i,article] of nodes.section.children.entries()){
     const key=article["data-key"]
     const r=rows[key],q=r.clocks[view.clock]
     assert(!seen.has(key))
     seen.add(key)
     if(order==="selected")assert.equal(key,view.keys[i])
     const arms=pair.methods.flatMap(m=>mask&2?[m,m+"2"]:[m])
     const samples=m=>raw[key].map(x=>{
       const wall=x.arms[m].wall
       return typeof wall==="number"?wall:wall[view.clock]
     })
     const ms=m=>med(samples(m))/1e6
     const s=q.scores[a+"-"+b]
     const ratio=testScore(q,s,a,b,samples(a),samples(b))
     if(s.decision==="Faster")faster++
     if(s.decision==="Slower")slower++
     if(!s.stable)held++
     const sortKey=order==="cost"?ms(a):order==="speed"?(s.stable?ratio:-1):0
     assert(last>=sortKey)
     last=sortKey
     const max=Math.max(...arms.map(ms))
     const [line,note,detail]=article.children
     const [subject,chart,result]=line.children
     assert.equal(subject.children[0].textContent,r.call)
     assert.equal(subject.children[1].textContent,r.context)
     assert.equal(chart.children.length,arms.length)
     assert.equal(note.children[0].textContent,r.scopes[pair.id])
     const fraction=100*(1-1/ratio)
     const saved=(fraction<=-.05?"−":"")+Math.abs(fraction).toFixed(1)+"%"
     const want=!s.stable?"—":mask&1?saved:ratio.toFixed(2)+"×"
     assert.equal(result.children[0].textContent,want)
     assert.equal(result.children[1].textContent,({Unstable:"Noisy repeat",Inconclusive:"Uncertain"})[s.decision]||s.decision)
     const [cols]=childrenWith(detail,"sample")
     assert.deepEqual(cols.children.map(x=>x.children[0].textContent),pair.methods.map(k=>names[k]))
     const code=cols.children.map(x=>x.children[1].textContent)
     assert.deepEqual(code,pair.methods.map(m=>r.examples[view.clock][m]))
     if(scalars){
       const actions=code.map(txt=>txt.match(/result = .+/)[0])
       assert.equal(actions[0],actions[1])
       assert.equal(code[0].includes("with rt."),a==="prior")
       assert.equal(code[1].includes("scalars=True"),b==="current")
     }else if(common){
       assert(code.every(txt=>txt.includes(r.call)))
       assert(!code[0].includes("with rt."))
       assert(code[1].includes("with rt.")||code[1].includes("with ("))
     }else{
       const calls=code.map(txt=>txt.match(/Table\.read\([^\n]+\)/)[0])
       assert.equal(calls[0],calls[1])
       assert(code.every(txt=>txt.includes("write_map(")===(view.clock==="map")))
       assert.equal(code[1].includes("masks=True"),b==="current")
     }
     for(const [n,k] of arms.entries()){
       const bar=chart.children[n],x=ms(k)
       const [title,track,t]=bar.children
       const fill=track.children[0]
       assert.equal(title.textContent,k.endsWith("2")?"↳ Repeat":names[k])
       assert.equal(t.textContent,time(x))
       assert.equal(q.times[k],x)
       assert(Math.abs(parseFloat(fill.style.width)-100*x/max)<1e-9)
       assert.equal(fill.className.includes("dot"),100*x/max<1)
       if(!k.endsWith("2")){
         const rep=samples(k+"2")
         assert.equal(q.checks[k][0],med(samples(k).map((t,i)=>t/rep[i])))
       }
       bars++
     }
     charts++
   }
   assert.deepEqual(seen,new Set(view.keys))
   const total=nodes["#counts"].textContent
   assert(total.startsWith(faster+" of "+seen.size+" faster"))
   if(slower)assert(total.includes(slower+" slower"))
   if(held)assert(total.includes(held+" withheld"))
   states++
 }
}
assert.equal(states,views.length*pairs.length*12)
assert.equal(charts,views.reduce((n,v)=>n+v.keys.length,0)*pairs.length*12)
assert.equal(bars,charts*3)
console.log(states,"settings,",charts,"comparisons,",bars,"bar lengths and times checked")
