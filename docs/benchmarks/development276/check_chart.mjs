import { readFileSync } from 'node:fs'
import { strict as assert } from 'node:assert'
import { runInNewContext } from 'node:vm'

const html = readFileSync(new URL('./results.html', import.meta.url), 'utf8')
const records = html.match(/<script id="records" type="application\/json">(.+?)<\/script>/s)[1]
const els = {records: {textContent: records}, axis:{}, cases:{}, size:{value:'super'}, arm:{value:'scope'}, label:{}}
const document = {getElementById: id => els[id]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1], {document}, {timeout:1000})
assert.equal(JSON.parse(records).length, 12)
for(const size of ['medium','large','super']) {
  els.size.value=size
  els.size.onchange()
  for(const arm of ['scope','local','repeat']) {
    els.arm.value=arm
    els.arm.onchange()
    const text = els.cases.innerHTML
    assert.equal(text.split('<article>').length, 5)
    assert.equal(text.split('Delegated').length, arm === 'local' ? 3 : 1)
    assert(!/undefined|NaN|Infinity/.test(text))
    const marks = [...text.matchAll(/class="dot(?: test)?" style="left:([-.\d]+)%"/g)]
    assert.equal(marks.length, 8)
    for (const m of marks) assert(+m[1] >= 0 && +m[1] <= 100)
    for(const row of JSON.parse(records).filter(x => x.size===size)) {
      assert(text.includes(row.title))
      assert(text.includes(row.pairs[arm].decision))
      assert(text.includes(row.pairs[arm].ratio.toFixed(2)+'×'))
    }
  }
}
console.log("All nine chart selections passed")
