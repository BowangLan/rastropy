import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const html=readFileSync(new URL('./results.html',import.meta.url),'utf8')
const records=html.match(/id="records">(.+?)<\/script>/s)[1]
const series=JSON.parse(records)
const elements={clock:{value:'wall'},comparison:{value:'current'},part:{value:'total'},
                label:{},plot:{},note:{},records:{textContent:records}}
const document={getElementById:id=>elements[id]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
assert.equal(series.length,5)
for(const k of ['wall','cpu']){
  elements.clock.value=k
  elements.clock.onchange()
  for(const b of ['current','control']){
    elements.comparison.value=b
    elements.comparison.onchange()
    for(const [mode,rows] of [['total',[0,1,4]],['bins',[1,2,3]]]){
      elements.part.value=mode
      elements.part.onchange()
      const articles=elements.plot.innerHTML.split('<article>').slice(1)
      assert.equal(articles.length,rows.length)
      const largest=Math.max(...rows.flatMap(i=>[series[i][k].seconds.stock,series[i][k].seconds[b]]))
      rows.forEach((i,j)=>{
        const x=series[i][k], a=articles[j]
        const [ratio,lo,hi]=b==='current'?x.speed:x.control
        const status=b==='current'?x.status:(x.stable?'Stable control':'Unstable control')
        for(const text of [series[i].name,status,ratio.toFixed(3)+'×',
          lo.toFixed(3)+'–'+hi.toFixed(3)+'×',x.seconds.stock.toFixed(2)+' s → '+x.seconds[b].toFixed(2)+' s']){
          assert(a.includes(text))
        }
        const widths=Array.from(a.matchAll(/width:([0-9.]+)%/g),m=>Number(m[1]))
        assert.deepEqual(widths,[x.seconds.stock,x.seconds[b]].map(v=>100*v/largest))
      })
    }
  }
}
console.log("Verified all 24 time, ratio and interval displays")
