import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const file = readFileSync(new URL('./results.html',import.meta.url),'utf8')
const records = file.match(/<script id="records" type="application\/json">(.+?)<\/script>/s)[1]
const series = JSON.parse(records)
const items = {stage:{value:"auto"},clock:{value:"total"},early:{},inner:{},draw:{},previous:{},note:{},cases:{},compare:{value:'0'},records:{textContent:records},axis:{}}
const document = {getElementById: k=>items[k]}
runInNewContext(file.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const fmt = v=>v<1 ? (1000*v).toFixed(2)+' ms' : v.toFixed(2)+' s'
assert.equal(series.length,24)
let count=0
for(const [j, [a,b]] of [['stock','current'],['previous','current'],['stock','control']].entries()){
  for(const stage of ['auto','slice','ray','guide']){
    if(j===1 && stage!=='guide') continue
    for(const clock of (stage==='guide'?['total','hi','render_exit']:['total','reductions'])){
    items.clock.value=clock
    items.stage.value=stage
    items.stage.onchange()
    const selected = series.filter(r=>r.phase===stage && r.clock===clock)
    items.compare.value=String(j)
    items.compare.onchange()
    assert(items.note.textContent.length>0)
    assert(items.axis.innerHTML.includes('>1×</span>'))
    assert.equal((items.cases.innerHTML.match(/rail reached/g)||[]).length,selected.filter(r=>r.pairs[j].low>=100&&r.stable).length)
    const out=items.cases.innerHTML
    assert(!/NaN|undefined|Infinity/.test(out))
    const parts=out.split(/<article class="(?:pipeline|filter)">/).slice(1)
    assert.equal(parts.length,stage==='guide'?2:3)
    parts.forEach((part,i)=>{
      const row=selected[i]
      const p=row.pairs[j]
      count++
      const status=!row.stable && j!==2 ? 'Unstable control' : p.decision
      for(const s of [row.title,status,p.ratio.toFixed(3)+'×',p.low.toFixed(3)+'–'+p.high.toFixed(3),
        fmt(row.seconds[a])+' → '+fmt(row.seconds[b])]) assert(part.includes(s))
      const point=Number(part.match(/class="dot" style="left:([0-9.]+)%"/)[1])
      const [,left,width]=part.match(/class="whisker" style="left:([0-9.]+)%;width:([0-9.]+)%"/).map(Number)
      assert(left>=0 && left<=point+1e-10 && left+width>=point-1e-10 && left+width<=100+1e-10)
    })
    }
  }
}
items.stage.value='guide'
items.compare.value='1'
items.compare.onchange()
assert.equal(items.previous.disabled,false)
items.clock.value='hi'
items.stage.value='auto'
items.stage.onchange()
assert.equal(items.previous.disabled,true)
assert.equal(items.compare.value,'0')
assert.equal(items.clock.value,'total')
items.clock.value='reductions'
items.stage.value='guide'
items.clock.onchange()
assert.equal(items.clock.value,'total')
assert.equal(count,54)
console.log("Verified 54 timing comparisons, the stage filter and interval markers")
