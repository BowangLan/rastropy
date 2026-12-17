import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html=readFileSync(new URL("./results.html",import.meta.url),"utf8")
const json=html.match(/<script type="application\/json" id="data">(.+?)<\/script>/s)[1]
const data=JSON.parse(json)
const items={view:{value:"pair"},rows:{},ticks:{},note:{},legend:{},data:{textContent:json}}
const document={getElementById:name=>items[name]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const fmt=t=>t>=1000?(t/1000).toFixed(2)+" s":t.toFixed(2)+" ms"
assert.equal(data.length,5)
for (const view of ["pair","control","center","oversample"]){
  items.view.value=view
  items.view.onchange()
  const ctl=view==="control",alt=!ctl && view!=="pair"
  assert(items.note.textContent.length>0 && items.legend.textContent.length>0)
  assert(items.ticks.innerHTML.includes(">1×</span>"))
  if(view==="pair")assert(items.ticks.innerHTML.includes(">100×</span>"))
  const rows=items.rows.innerHTML.split(/<article class="/).slice(1)
  assert.equal(rows.length,data.length)
  rows.forEach((v,i)=>{
    const row=data[i], w=row.clocks.wall, r=row[view]
    assert(!/NaN|Infinity|undefined/.test(v))
    const median=alt?w[view]/w.current:r.median
    assert(v.includes(row.label))
    assert(v.includes(median.toFixed(ctl?3:2)+"×"))
    assert(v.includes(fmt(w[alt?view:"stock"])+" → "+fmt(w[ctl?"control":"current"])))
    const pos=Number(v.match(/class="point" style="left:([0-9.]+)%"/)[1])
    assert(pos>=0 && pos<=100)
    if(alt){
      const d=row.differences[view]
      assert(v.includes(d.maximum.toPrecision(4)))
      assert(v.includes(d.changed.toLocaleString("en-US")+" of "+d.count.toLocaleString("en-US")))
      assert(!v.includes("interval"))
    }else{
      assert(v.includes(r.low.toFixed(2)+"–"+r.high.toFixed(2)+"×"))
      assert(v.includes(ctl?(row.stable?"Stable":"Unstable"):row.verdict))
      assert.equal(v.startsWith('hit"'),!ctl && row.stable && r.low>=100)
      const [,left,width]=v.match(/class="interval" style="left:([0-9.]+)%;width:([0-9.]+)%"/).map(Number)
      assert(left>=0 && left<=pos+1e-10 && left+width>=pos-1e-10 && left+width<=100+1e-10)
    }
  })
}
console.log("Verified five workloads and all four comparisons")
