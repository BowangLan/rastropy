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
  "#copies":element(),section:element(),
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
const clocks=["catalog","table","retained","close"]
for(const button of buttons){
  const key=button.dataset.key
  const raw=JSON.parse(read(key+".json"))
  const g=records[key]
  const ref=reference[key]
  assert.equal(g.size,ref.inputs.rows)
  assert.equal(g.fields,ref.columns.length)
  assert.equal(g.stride,ref.columns.reduce((s,c)=>s+c.width,0))
  assert.equal(g.strings,ref.columns.filter(c=>c.fmt.endsWith("A")).length)
  button.click()
  for(let mask=0;mask<8;mask++){
    for(const [id,i] of [["saved",1],["repeat",2],["copies",4]]){
      nodes["#"+id].checked=Boolean(mask&i)
      nodes["#"+id].change()
    }
    assert.equal(button["aria-pressed"],"true")
    assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
    assert(nodes["#about"].textContent.includes(g.size.toLocaleString("en-US")+" rows"))
    assert(nodes["#about"].textContent.includes(g.fields+" fields ("+g.strings+" text)"))
    assert.equal(nodes.section.children.length,clocks.length)
    for(const [i,k] of clocks.entries()){
      const row=g.clocks[k]
      const article=nodes.section.children[i]
      const arms=["stock",...(mask&2?["repeat"]:[]),...(mask&4&&i<2?["copies"]:[]),"current",...(mask&2&&i>=2?["copies"]:[])]
      const run=a=>raw.samples.map(s=>s.arms[a].times[k].wall)
      const max=Math.max(...arms.map(a=>mid(run(a))))/1e6
      const paired=(a,b)=>{const d=run(b);return mid(run(a).map((v,j)=>v/d[j]))}
      assert.equal(row.rounds,raw.samples.length)
      const stable=x=>x[1]>=.95&&x[2]<=1.05
      assert.equal(row.stable,stable(row.control)&&(i<2||stable(row.native_repeat)))
      if(i>=2)assert.equal(row.native_repeat[0],paired("copies","current"))
      assert.equal(row.control[0],paired("stock","repeat"))
      assert.equal(row.paired[0],paired("stock","current"))
      assert.equal(Boolean(row.copy),i<2)
      if(i<2){
        assert.equal(row.copy[0],paired("stock","copies"))
        assert.equal(row.after[0],paired("copies","current"))
      }
      assert.equal(article.children.filter(n=>n.className?.startsWith("bar ")).length,arms.length)
      const details=article.children.at(-1)
      assert.equal(details.tag,"details")
      const text=details.children.find(c=>c.tag==="pre").textContent
      if(i<2){
        assert(text.includes("with rt.accelerate_table_records(), rt.accelerate_fits_text():"))
        assert(text.includes("Table(rows)"))
        assert(text.includes("fits.getdata(path, 1, memmap=True)"))
        assert.equal(text.split("= load(path)").length,3)
      }else{
        assert(text.includes("with rt.accelerate_fits_close():"))
        assert(text.includes("hdus.close()"))
        assert(text.includes("columns = hdu.columns"))
        assert.equal(text.split("= keep(path)").length,3)
      }
      const summary=details.children.map(c=>c.textContent).join(" ")
      assert.equal(summary.includes("Astropy / Rastropy"),row.stable)
      assert.equal(summary.includes("Native repeat / Rastropy"),i>=2)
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
        if(a==="stock"||a==="repeat"||a==="copies"&&i>=2)assert.equal(value,a==="stock"?"Base":"Check")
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
assert.equal(charts,128)
assert.equal(bars,384)
console.log(charts,"charts and",bars,"bars matched raw paired measurements")
