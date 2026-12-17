import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html=readFileSync(new URL("./results.html",import.meta.url),"utf8")
const json=html.match(/<script type="application\/json" id="data">(.+?)<\/script>/s)[1]
const records=JSON.parse(json)
const items={view:{value:"pair"},rows:{},ticks:{},note:{},legend:{},data:{textContent:json}}
const document={getElementById:name=>items[name]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const fmt=t=>t>=1000?(t/1000).toFixed(2)+" s":t.toFixed(2)+" ms"
assert.equal(records.length,6)
for (const view of ["pair","control","previous"]){
  const data=records.filter(v=>v[view])
  assert.equal(data.length,view==="previous"?1:6)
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
    const median=r.median
    assert(v.includes(row.label))
    assert(v.includes(median.toFixed(ctl?3:2)+"×"))
    assert(v.includes(fmt(w[alt?view:"stock"])+" → "+fmt(w[ctl?"control":"current"])))
    const pos=Number(v.match(/class="point" style="left:([0-9.]+)%"/)[1])
    assert(pos>=0 && pos<=100)
    assert(v.includes(r.low.toFixed(2)+"–"+r.high.toFixed(2)+"×"))
    assert(v.includes(alt?row.increment:ctl?(row.stable?"Stable":"Unstable"):row.verdict))
    assert.equal(v.startsWith('hit"'),!ctl && !alt && row.stable && r.low>=100)
    const [,left,width]=v.match(/class="interval" style="left:([0-9.]+)%;width:([0-9.]+)%"/).map(Number)
    assert(left>=0 && left<=pos+1e-10 && left+width>=pos-1e-10 && left+width<=100+1e-10)
  })
}
console.log("Verified all six workloads and three comparisons")
