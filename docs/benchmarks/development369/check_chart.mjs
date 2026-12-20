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
const nodes={
  "#timings":{textContent:payload},"#about":{},"#saved":element(),"#repeat":element(),
  section:element(),
}
const document={
  querySelector:key=>nodes[key],
  querySelectorAll:key=>key==="button"?buttons:[],
  createElement:tag=>Object.assign(element(),{tag}),
}
function mid(values){
  const sorted=values.toSorted?values.toSorted((a,b)=>a-b):[...values].sort((a,b)=>a-b)
  const i=sorted.length/2
  return (sorted[i-1]+sorted[i])/2
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:2000})
assert.equal(buttons[0]["aria-pressed"],"true")
const tasks=["detector","select","groups"]
assert.deepEqual(Object.keys(records),tasks)
const times=ms=>ms>=1000?(ms/1000).toFixed(3)+" s":ms.toFixed(ms<100?2:1)+" ms"
const stable=([,lo,hi])=>lo>=.95&&hi<=1.05
let charts=0,bars=0
for(const button of buttons)for(let mode=0;mode<4;mode++){
  const base=button.dataset.key
  button.click()
  for(const [name,bit] of [["saved",1],["repeat",2]]){
    const e=nodes["#"+name]
    e.checked=Boolean(mode&bit)
    e.change()
  }
  assert.equal(button["aria-pressed"],"true")
  assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
  assert.match(nodes["#about"].textContent,base==="stock"?/getval/:/once/)
  const main=nodes.section
  assert.equal(main.children.length,3)
  for(const [i,task] of tasks.entries()){
    const group=records[task]
    const samples=JSON.parse(read(task+".json")).samples
    assert.equal(group.rounds,samples.length)
    const arm=a=>samples.map(s=>s.arms[a].wall/s.arms[a].batch)
    const pair=(a,b)=>{const d=arm(b);return mid(arm(a).map((v,j)=>v/d[j]))}
    const methods=base==="stock"?["stock","once","current","fixed"]:["once","current","fixed"]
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
        const share=(saved<-.05?"−":"")+Math.abs(saved).toFixed(1)+"%"
        const want=mode&1?share:ratio.toFixed(2)+"×"
        assert.equal(metric,pass?want:"—")
      }
      bars++
    }
    for(const a of methods)assert.equal(group.checks[a][0],pair(a,a+"2"))
    const details=article.children.at(-1)
    const example=details.children.find(c=>c.tag==="pre").textContent
    assert.match(example,/accelerate_fits_getval\(\)/)
    assert.match(example,/assume_immutable=True/)
    assert.match(example,/assert original == read_once == reread == fixed/)
    assert(example.includes(i===0?"getheader":task+"(paths, read_once=True)"))
    charts++
  }
}
assert.equal(charts,24)
assert.equal(bars,126)
console.log(charts,"task displays,",bars,"bar lengths and labels verified")
