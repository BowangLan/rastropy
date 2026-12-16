import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const file = readFileSync(new URL('./results.html',import.meta.url),'utf8')
const records = file.match(/<script id="records" type="application\/json">(.+?)<\/script>/s)[1]
const series = JSON.parse(records)
assert.deepEqual(Object.keys(series),["reused","initial","local"])
const items = {series:{value:"reused"},note:{},cases:{},compare:{value:'2'},records:{textContent:records},axis:{}}
const document = {getElementById: k=>items[k]}
runInNewContext(file.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
for(const [name,rows] of Object.entries(series)){
items.series.value=name
items.series.onchange()
assert.equal(rows.length,name==="local" ? 1 : 3)
assert(items.note.textContent.length>0)
for(let i=0;i<4;i++){
  items.compare.value=String(i)
  items.compare.onchange()
  const out=items.cases.innerHTML
  assert(!/NaN|undefined|Infinity/.test(out))
  const parts=out.split('<article>').slice(1)
  assert.equal(parts.length,rows.length)
  parts.forEach((part,j)=>{
    const p=rows[j].pairs[i]
    for(const s of [rows[j].title,p.decision,p.ratio.toFixed(2)+'×',p.low.toFixed(2)+'–'+p.high.toFixed(2)]) assert(part.includes(s))
    const point=Number(part.match(/class="dot" style="left:([0-9.]+)%"/)[1])
    assert(point>=0 && point<=100)
  })
}
}
console.log("Verified all comparisons on the three independent runs")
