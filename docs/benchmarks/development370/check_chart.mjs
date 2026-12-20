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
assert.deepEqual(buttons.map(b=>b.dataset.key),["stock","once"])
const tabs=Array.from(html.matchAll(/<button data-section="(\w+)"/g),
  ([,section])=>Object.assign(element(),{dataset:{section}}))
assert.deepEqual(tabs.map(t=>t.dataset.section),["tasks","pairs"])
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
const views={pairs:["jwst","hst","legacy","sdss"],tasks:["cos","schema"]}
assert.deepEqual(Object.keys(records),[...views.pairs,...views.tasks])
const times=ms=>ms>=1000?(ms/1000).toFixed(3)+" s":ms.toFixed(ms<10?3:2)+" ms"
const stable=([,lo,hi])=>lo>=.95&&hi<=1.05
let charts=0,bars=0
assert.equal(nodes.section.children.length,2)
assert.equal(tabs[0]["aria-pressed"],"true")
for(const tab of tabs)for(const button of buttons)for(let mode=0;mode<4;mode++){
  tab.click()
  const tasks=views[tab.dataset.section]
  assert.equal(tab["aria-pressed"],"true")
  assert.equal(tabs.filter(b=>b["aria-pressed"]==="true").length,1)
  const base=button.dataset.key
  button.click()
  for(const [name,bit] of [["saved",1],["repeat",2]]){
    const e=nodes["#"+name]
    e.checked=Boolean(mode&bit)
    e.change()
  }
  assert.equal(button["aria-pressed"],"true")
  assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
  assert.match(nodes["#about"].textContent,base==="stock"?/getheader/:/once/)
  const main=nodes.section
  assert.equal(main.children.length,tasks.length)
  for(const [i,task] of tasks.entries()){
    const group=records[task]
    const samples=JSON.parse(read(task+".json")).samples
    assert.equal(group.rounds,samples.length)
    const arm=a=>samples.map(s=>s.arms[a].wall/s.arms[a].batch)
    const pair=(a,b)=>{const d=arm(b);return mid(arm(a).map((v,j)=>v/d[j]))}
    const methods=base==="stock"?["stock","once","prior","current"]:["once","prior","current"]
    const names=methods.flatMap(a=>mode&2?[a,a+"2"]:[a])
    const max=Math.max(...names.map(a=>mid(arm(a))))/1e6
    const article=main.children[i]
    const lines=article.children.filter(e=>e.className?.startsWith("bar "))
    assert.equal(lines.length,names.length)
    assert.equal(article.children[0].children[0].textContent,group.title)
    for(const [j,a] of names.entries()){
      const bar=lines[j]
      assert.equal(bar.className.split(" ")[1],a)
      const ms=mid(arm(a))/1e6
      assert.equal(group.times[a],ms)
      assert.equal(bar.children[2].textContent,times(ms))
      const width=parseFloat(bar.children[1].children[0].style.width)
      assert(Math.abs(width-100*ms/max)<1e-8)
      const metric=bar.children[3].textContent
      if(a===base)assert.equal(metric,"Base")
      else if(a.endsWith("2"))assert.equal(metric,"Check")
      else{
        const ratio=pair(base,a)
        const score=group.scores[base+"-"+a]
        assert.equal(score.paired[0],ratio)
        const pass=stable(group.checks[base])&&stable(group.checks[a])
        assert.equal(score.stable,pass)
        assert.equal(score.hundred,pass&&score.paired[1]>=100)
        const saved=100*(1-1/ratio)
        const share=Math.abs(saved)<.05?"0.0%":(saved<0?"−":"")+Math.abs(saved).toFixed(1)+"%"
        const want=mode&1?share:ratio.toFixed(2)+"×"
        assert.equal(metric,pass?want:"—")
      }
      bars++
    }
    for(const a of methods)assert.equal(group.checks[a][0],pair(a,a+"2"))
    const details=article.children.at(-1)
    const example=details.children.find(c=>c.tag==="pre").textContent
    const method=({cos:"cos_inventory",schema:"catalog_schemas"})[task]||"header_pairs"
    assert.match(example,/with rt\.accelerate_fits\(\):/)
    assert.match(example,/with rt\.accelerate_fits_getheader\(\):/)
    assert.match(example,/assert original == read_once == scan == direct/)
    assert(example.includes(method+"(paths, open_once=True)"))
    assert.equal(example.split(method+"(paths)").length,4)
    assert(article.children[0].children[1].textContent.endsWith(group.count+" "+group.unit))
    const text=article.children.find(c=>c.className==="summary").textContent
    for(const a of ["prior","current"]){
      const label=a==="prior"?"Scan":"Direct"
      const score=group.scores[base+"-"+a]
      const dt=group.times[base]-group.times[a]
      if(!score.stable)assert(text.includes(label+" has a noisy comparison."))
      else if(score.decision==="Faster"&&dt>0)assert(text.includes(label+" saves "+times(dt)))
      else if(score.decision==="Slower"&&dt<0)assert(text.includes(label+" takes "+times(-dt)+" longer."))
      else assert(text.includes(label+" shows no clear change."))
    }
    charts++
  }
}
assert.equal(charts,48)
assert.equal(bars,252)
console.log(charts,"task displays,",bars,"bar lengths and labels verified")
