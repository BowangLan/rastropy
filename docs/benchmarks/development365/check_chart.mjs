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
assert.deepEqual(buttons.map(b=>b.dataset.key),["standard","medium","large","super"])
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
assert.equal(buttons.at(-1)["aria-pressed"],"true")
let charts=0, bars=0
for(const button of buttons){
  const key=button.dataset.key
  const raw=JSON.parse(read(key+".json"))
  const group=records[key]
  button.click()
  for(let mask=0;mask<4;mask++){
    for(const [id,i] of [["saved",1],["repeat",2]]){
      nodes["#"+id].checked=Boolean(mask&i)
      nodes["#"+id].change()
    }
    assert.equal(button["aria-pressed"],"true")
    assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
    assert(nodes["#about"].textContent.includes(group.size.toLocaleString("en-US")+" stars"))
    assert.equal(group.size,raw.gate.rows)
    assert.equal(group.blocks,raw.gate.lengths.length)
    assert.equal(nodes.section.children.length,4)
    for(const [i,clock] of ["job","helper","motion","basis"].entries()){
      const row=group.clocks[clock]
      const article=nodes.section.children[i]
      const choices=["current"]
      const arms=["stock",...(mask&2?["repeat"]:[]),...choices]
      const run=arm=>raw.samples.map(s=>s.arms[arm].times[clock].wall)
      const max=Math.max(...arms.map(a=>mid(run(a))))/1e6
      assert.equal(row.rounds,raw.samples.length)
      assert.equal(row.stable,row.control[1]>=.95&&row.control[2]<=1.05)
      assert.equal(article.children.filter(n=>n.className?.startsWith("bar ")).length,arms.length)
      const details=article.children.at(-1)
      assert.equal(details.tag,"details")
      const code=details.children.find(c=>c.tag==="pre").textContent
      assert(code.includes("accelerate_space_motion()"))
      const call = {job:"advance(",helper:"correct(",motion:".apply_space_motion(",basis:".represent_as("}[clock]
      assert.equal(code.split(call).length,3)
      assert.equal(details.children[0].textContent,"Compare code and 95% intervals")
      const repeat=run("repeat")
      assert.equal(row.control[0],mid(run("stock").map((v,j)=>v/repeat[j])))
      const stock=run("stock")
      assert.equal(row.paired[0],mid(run("current").map((v,j)=>stock[j]/v)))
      for(const [j,a] of arms.entries()){
        const bar=article.children[j+1]
        assert.equal(bar.className,"bar "+a)
        const elapsed=mid(run(a))/1e6
        assert.equal(row.times[a],elapsed)
        const width=parseFloat(bar.children[1].children[0].style.width)
        assert(Math.abs(width-100*elapsed/max)<1e-8)
        const time=bar.children[2].textContent
        const factor=time.endsWith(" ms")?1:time.endsWith(" µs")?.001:1000
        assert(Math.abs(parseFloat(time)*factor-elapsed)<=Math.max(.051,.00051*factor))
        const value=bar.children.at(-1).textContent
        if(!choices.includes(a))assert.equal(value,a==="stock"?"Base":"Check")
        else if(!row.stable)assert.equal(value,"—")
        else{
          const current=run(a)
          const ratio=mid(run("stock").map((x,k)=>x/current[k]))
          assert.equal(row.paired[0],ratio)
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
assert.equal(charts,64)
assert.equal(bars,160)
console.log(charts,"charts and",bars,"bars matched raw paired measurements")
