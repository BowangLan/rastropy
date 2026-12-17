import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"
import assert from "node:assert/strict"

const html=readFileSync(new URL("./results.html",import.meta.url),"utf8")
const source=html.match(/id="records">(.+?)<\/script>/s)[1]
const records=JSON.parse(source)
const controls={
  chart:{}, note:{}, part:{value:"pipeline"}, pair:{value:"AD"}, clock:{value:"wall"},
  records:{textContent:source}
}
const document={getElementById:id=>controls[id]}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const fmt=v=>v>=1000?(v/1000).toFixed(3)+" s":v.toFixed(2)+" ms"
let checks=0
for(const clock of ["wall","cpu"]){
  controls.clock.value=clock
  controls.clock.onchange()
  for(const part of ["pipeline","input"]){
    controls.part.value=part
    controls.part.onchange()
    for(const pair of ["AD","AC","CD","AB"]){
      controls.pair.value=pair
      controls.pair.onchange()
      const sections=controls.chart.innerHTML.split("<article>").slice(1)
      assert.equal(sections.length,2)
      for(const [i,section] of sections.entries()){
        const key=i===0?part:"audit", control=pair==="AB"
        const [a,b]=control?[.9,1.1]:key==="pipeline"&&pair!=="CD"?[0,300]:i===1?[.9,1.3]:[.8,2.2]
        const scale=v=>100*(v-a)/(b-a)
        const rows=section.split('<div class="row ').slice(1)
        assert.equal(rows.length,3)
        rows.forEach((row,j)=>{
          const item=records[j]
          const v=item[key][clock]
          const [mid,lo,hi]=control?v.stock:v.ratios[pair].interval
          const label=control?(v.stable?"Stable":"Unstable"):v.ratios[pair].status
          const f=n=>n.toFixed(mid>10?2:3)
          for(const text of [
            i===1?item.observations+" files":item.quarters+" quarters",
            f(mid)+"×",f(lo)+"–"+f(hi)+"× · "+label,
            fmt(v.ms[pair[0]])+" → "+fmt(v.ms[pair[1]])
          ]) assert(row.includes(text),text)
          assert(lo>=a && hi<=b,JSON.stringify([key,pair,lo,hi]))
          assert(row.includes('class="band" style="left:'+scale(lo)+'%;width:'+(scale(hi)-scale(lo))+'%"'))
          assert(row.includes('class="dot" style="left:'+scale(mid)+'%"'))
          checks++
        })
      }
    }
  }
}
console.log("Verified",checks,"intervals, markers, time pairs and control decisions")
