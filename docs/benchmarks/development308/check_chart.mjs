import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const file = readFileSync(new URL('./results.html', import.meta.url), 'utf8')
const records = file.match(/<script id="records" type="application\/json">(.+?)<\/script>/s)[1]
const data = JSON.parse(records)
const items = {note:{}, cases:{}, compare:{value:'0'}, records:{textContent:records}, axis:{}}
const document = {getElementById: k=>items[k]}
runInNewContext(file.match(/<script>(.+?)<\/script>/s)[1], {document}, {timeout:1000})
const fmt = s=>s>=1 ? s.toFixed(2)+' s' : (s*1000).toFixed(2)+' ms'
assert.equal(data.length,9)
for (const [j,[a,b]] of [['stock','current'],['previous','current'],['stock','control']].entries()){
  items.compare.value=String(j)
  items.compare.onchange()
  assert(items.note.textContent.length>0)
  assert(items.axis.innerHTML.includes('>1×</span>'))
  assert.equal(items.axis.innerHTML.includes('1.6×'),j!==2)
  for (const name of ['Complete match and measure','First match with a fresh tree','Repeat match with the cached tree']) assert(items.cases.innerHTML.includes('<h2>'+name+'</h2>'))
  const parts=items.cases.innerHTML.split(/<section class="[^"]+">/).slice(1)
  assert.equal(parts.length,9)
  parts.forEach((part,i)=>{
    const row=data[i]
    const p=row.pairs[j]
    const status=!row.stable && j!==2 ? 'Unstable control' : p.decision
    const title='ZTF · '+row.tier
    for(const s of [title,status,p.ratio.toFixed(3)+'×',p.low.toFixed(3)+'–'+p.high.toFixed(3),
      fmt(row.seconds[a])+' → '+fmt(row.seconds[b])]) assert(part.includes(s))
    const point=Number(part.match(/class="dot" style="left:([0-9.]+)%"/)[1])
    const [,left,width]=part.match(/class="band" style="left:([0-9.]+)%;width:([0-9.]+)%"/).map(Number)
    assert(left>=0 && left<=point+1e-10 && left+width>=point-1e-10 && left+width<=100+1e-10)
  })
}
console.log('Verified 27 timing comparisons and interval markers')
