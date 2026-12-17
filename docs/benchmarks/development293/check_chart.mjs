import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html = readFileSync(new URL("./results.html",import.meta.url),"utf8")
const source = html.match(/id="records">(.+?)<\/script>/s)[1]
const items = JSON.parse(source)
const controls = {clock:{value:"wall"},comparison:{value:"speed"},chart:{},note:{},
                  records:{textContent:source}}
const document = {getElementById: id => controls[id]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
assert.equal(items.length,3)
const ms = t => t>=1000 ? (t/1000).toFixed(3)+" s" : t.toFixed(2)+" ms"
let count = 0
for(const key of ["wall","cpu"]){
  controls.clock.value=key
  controls.clock.onchange()
  for(const mode of ["speed","control"]){
    controls.comparison.value=mode
    controls.comparison.onchange()
    const articles=controls.chart.innerHTML.split("<article>").slice(1)
    assert.equal(articles.length,items.length)
    const isSpeed = mode==="speed"
    const scale=x=>isSpeed?100*Math.log10(x)/3:500*(x-.9)
    items.forEach((d,i)=>{
      const article=articles[i]
      assert(article.includes(d.quarters+" quarters"))
      assert(article.includes(d.n.toLocaleString("en-US")+" points"))
      assert(article.includes(d.edges+" edges"))
      const rows=article.split('<div class="row ').slice(1)
      assert.equal(rows.length,2)
      for(const [j,part] of ["whole","fit"].entries()){
        const m=d.timings[part][key]
        const row=rows[j]
        assert(row.startsWith(part))
        const [ratio,low,high]=m[mode]
        const label=x=>x.toFixed(isSpeed?2:3)
        for(const text of [
          label(ratio)+"×",label(low)+"–"+label(high)+"×",
          ms(m.ms[0])+" → "+ms(m.ms[isSpeed?2:1]),
          isSpeed?m.status:(m.stable?"Stable":"Unstable"),
        ]) assert(row.includes(text))
        assert(scale(low)>=0 && scale(high)<=100)
        assert(row.includes('class="dot" style="left:'+scale(ratio)+'%"'))
        assert(row.includes('class="band" style="left:'+scale(low)+'%;width:'+(scale(high)-scale(low))+'%"'))
        count++
      }
    })
  }
}
console.log("Verified",count,"positions, intervals, timings and verdicts")
