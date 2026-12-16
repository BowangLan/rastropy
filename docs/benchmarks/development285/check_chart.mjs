import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const file = readFileSync(new URL('./results.html',import.meta.url),'utf8')
const records = file.match(/<script id="records" type="application\/json">(.+?)<\/script>/s)[1]
const data = JSON.parse(records)
const items = {build:{value:"guard"},stage:{value:"hot"},note:{},cases:{},compare:{value:'0'},records:{textContent:records},axis:{}}
const document = {getElementById: k=>items[k]}
runInNewContext(file.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const fmt = v=>v<0.5 ? (1000*v).toFixed(2)+' ms' : v.toFixed(2)+' s'
for(const build of ['initial','guard']){
  items.build.value=build
  items.build.onchange()
  const series=data[build]
  assert.equal(series.length,12)
  for(const [j, [a,b]] of [['stock','current'],['previous','current'],['stock','control']].entries()){
    for(const stage of ['cold','hot','pair']){
      items.stage.value=stage
      items.stage.onchange()
      const selected = series.filter(r=>r.mode==='mosaic'||r.mode===stage)
      items.compare.value=String(j)
      items.compare.onchange()
      assert(items.note.textContent.length>0)
      assert.equal(items.axis.innerHTML.includes('100×'),j===0)
      assert.equal((items.cases.innerHTML.match(/rail reached/g)||[]).length,selected.filter(r=>r.pairs[j].low>=100&&r.stable).length)
      const out=items.cases.innerHTML
      assert(!/NaN|undefined|Infinity/.test(out))
      const parts=out.split('<article>').slice(1)
      assert.equal(parts.length,6)
      parts.forEach((part,i)=>{
        const row=selected[i]
        const p=row.pairs[j]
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
console.log("Verified 108 timing comparisons and interval markers")
