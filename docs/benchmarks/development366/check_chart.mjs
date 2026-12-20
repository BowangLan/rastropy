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
assert.deepEqual(buttons.map(b=>b.dataset.key),["standard","visual","pipeline","large","super"])
const nodes={
  "#timings":{textContent:payload},"#about":{},"#saved":element(),"#repeat":element(),
  "#grouped":element(),section:element(),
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
assert.equal(buttons.at(-1)["aria-pressed"],"true")
let charts=0, bars=0
const reference=Object.assign({},...read("reference.jsonl").trim().split("\n").map(x=>JSON.parse(x)))
const clocks=["job","calculate","lookback_time","comoving_distance","absorption_distance"]
for(const button of buttons){
  const key=button.dataset.key
  const raw=JSON.parse(read(key+".json"))
  const g=records[key]
  const ref=reference[key]
  assert.equal(g.size,ref.sample.count)
  assert.equal(g.distinct,ref.distinct)
  assert.equal(g.field,ref.options.field)
  assert.deepEqual(g.options,ref.options)
  button.click()
  for(let mask=0;mask<8;mask++){
    for(const [id,i] of [["saved",1],["repeat",2],["grouped",4]]){
      nodes["#"+id].checked=Boolean(mask&i)
      nodes["#"+id].change()
    }
    assert.equal(button["aria-pressed"],"true")
    assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
    assert(nodes["#about"].textContent.includes(g.size.toLocaleString("en-US")+" spectra"))
    assert(nodes["#about"].textContent.includes(g.distinct.toLocaleString("en-US")+" distinct"))
    assert.equal(nodes.section.children.length,clocks.length)
    for(const [i,k] of clocks.entries()){
      const row=g.clocks[k]
      const article=nodes.section.children[i]
      const arms=["stock",...(mask&2?["repeat"]:[]),...(mask&4&&i<2?["unique"]:[]),"current"]
      const run=a=>raw.samples.map(s=>s.arms[a].times[k].wall)
      const max=Math.max(...arms.map(a=>mid(run(a))))/1e6
      const paired=(a,b)=>{const d=run(b);return mid(run(a).map((v,j)=>v/d[j]))}
      assert.equal(row.rounds,raw.samples.length)
      assert.equal(row.stable,row.control[1]>=.95&&row.control[2]<=1.05)
      assert.equal(row.control[0],paired("stock","repeat"))
      assert.equal(row.paired[0],paired("stock","current"))
      assert.equal(Boolean(row.grouping),i<2)
      if(i<2){
        assert.equal(row.grouping[0],paired("stock","unique"))
        assert.equal(row.after[0],paired("unique","current"))
      }
      assert.equal(article.children.filter(n=>n.className?.startsWith("bar ")).length,arms.length)
      const details=article.children.at(-1)
      assert.equal(details.tag,"details")
      const text=details.children.find(c=>c.tag==="pre").textContent
      assert(text.includes("with rt.accelerate_curved_distances():"))
      const call=({job:"attach(",calculate:"distances(model,"}[k]||"model."+k+"(")
      assert.equal(text.split(call).length,3)
      if(k==="job"){
        assert.equal(text.split('field="'+g.field+'"').length,3)
        assert.equal(text.includes("paired=True"),g.options.paired)
        assert.equal(text.includes("limit=16384"),Boolean(g.options.limit))
      }
      assert.equal(details.children[0].textContent,"Compare code and 95% intervals")
      for(const [j,a] of arms.entries()){
        const bar=article.children[j+1]
        assert.equal(bar.className,"bar "+a)
        const elapsed=mid(run(a))/1e6
        assert.equal(row.times[a],elapsed)
        const fill=bar.children[1].children[0]
        const width=parseFloat(fill.style.width)
        assert(Math.abs(width-100*elapsed/max)<1e-8)
        assert.equal(fill.className.includes("dot"),width<1)
        const time=bar.children[2].textContent
        const factor=time.endsWith(" ms")?1:time.endsWith(" µs")?.001:1000
        assert(Math.abs(parseFloat(time)*factor-elapsed)<=Math.max(.051,.00051*factor))
        const value=bar.children.at(-1).textContent
        if(a==="stock"||a==="repeat")assert.equal(value,a==="stock"?"Base":"Check")
        else if(!row.stable)assert.equal(value,"—")
        else{
          const ratio=paired("stock",a)
          if(mask&1){
            assert(value.endsWith("%"))
            assert(Math.abs(parseFloat(value.replace("−","-"))-(1-1/ratio)*100)<.051)
          }else assert.equal(value,ratio.toFixed(2)+"×")
        }
        bars++
      }
      charts++
    }
  }
}
assert.equal(charts,200)
assert.equal(bars,540)
console.log(charts,"charts and",bars,"bars matched raw paired measurements")
