// Exercise the offline chart on a minimal DOM without loading network resources.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html = readFileSync(new URL("./compare.html", import.meta.url), "utf8")
assert.doesNotMatch(html,/<script src=|<link |fetch\(/)
const payload = html.match(/<script id="timings" type="application\/json">(.+?)<\/script>/s)[1]
const records = JSON.parse(payload)
function element() {
  return {
    children: [],
    append(child) { this.children.push(child) },
    replaceChildren() { this.children.length = 0 },
    setAttribute(name, value) { this[name] = value },
    addEventListener(name, handler) { this[name] = handler },
  }
}
const buttons = Array.from(html.matchAll(/<button data-key="(\w+)"/g),
  ([,key]) => Object.assign(element(), {dataset:{key}}))
assert.deepEqual(buttons.map(b => b.dataset.key), ["overview","sites","track","batch"])
const nodes = {
  "#timings": {textContent:payload}, "#about": {}, ".toggles":{}, "#toggle-job":{},
  "#job":element(), "#repeat":element(), section:element(), "#hint":{},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "button" ? buttons : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:2000})
const {sites,standard,medium,large,super:full} = records
const tracks=[standard,medium,large,full]
assert.deepEqual(tracks.map(r=>r.job.rounds),[48,36,24,24])
assert.equal(sites.call.rounds,48)
let checks=0
for(const button of buttons) {
  const tab=button.dataset.key
  const batch=tab==="batch"
  button.click()
  for(let mask=0;mask<4;mask++) {
    for(const [k,v] of [["job",1],["repeat",2]]){
      nodes["#"+k].checked=Boolean(mask&v)
      nodes["#"+k].change()
    }
    assert.equal(button["aria-pressed"],"true")
    assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
    assert.equal(nodes["#toggle-job"].hidden,tab!=="track")
    assert.equal(nodes[".toggles"].hidden,batch)
    assert.equal(nodes["#hint"].hidden,!batch)
    const rows={
      overview:[sites.call,sites.job,full.call,full.job],
      sites:[sites.call,sites.registry,sites.job,sites.vector],
      batch:[sites.vector],
      track:tracks.map(group=>group[mask&1?"job":"call"]),
    }[tab]
    assert.equal(nodes.section.children.length,rows.length)
    for(const [i,r] of rows.entries()){
      const article=nodes.section.children[i]
      const score=batch?r.batch:r
      const arms=batch?["stock","project"]:["stock","current"]
      if(!batch && mask&2)arms.push("repeat")
      const times=batch?{stock:sites.call.times.stock,project:sites.vector.times.stock}:r.times
      const max=Math.max(...arms.map(k=>times[k]))
      assert.equal(article.children.length,arms.length+1)
      assert.ok(article.innerHTML.includes(score.stable?score.paired[0].toFixed(2)+"×":"Withheld"))
      if(score.decision!=="Faster")assert.doesNotMatch(article.innerHTML,/% less time/)
      assert.ok(article.innerHTML.includes(batch?"Astropy alone":tab==="track"?r.detail:r.name))
      for(const [j,k] of arms.entries()){
        const bar=article.children[j]
        const t=times[k]
        const stamp=max>=1000?(t/1000).toFixed(3)+" s":
          max<1?(t*1000).toFixed(2)+" µs":t.toFixed(3)+" ms"
        const label=batch?["113 calls","One call"][j]:["Astropy","Rastropy","Repeat"][j]
        assert.equal(bar.className,"bar "+k)
        assert.equal(bar["aria-label"],label+" "+stamp)
        assert.ok(bar.innerHTML.includes(stamp))
        assert.ok(bar.innerHTML.includes("width:"+100*t/max+"%"))
        checks++
      }
      const details=article.children.at(-1)
      assert.ok(details.innerHTML.includes(r.rounds+" rounds"))
      assert.ok(details.innerHTML.includes(r.control[1].toFixed(3)))
      if(score.stable)assert.ok(details.innerHTML.includes(score.paired[2].toFixed(3)))
      const code=details.children[0].textContent
      assert.ok(code.includes(r.imports))
      if(batch){
        assert.doesNotMatch(code,/rastropy/)
        assert.ok(code.includes(sites.vector.call) && code.includes(sites.call.call))
      }else{
        assert.ok(code.includes("with rastropy.accelerate_geodetic():"))
        const ext=r.task==="sites"?"ecsv":"fits"
        for(const path of ["original","fast"]){
          assert.ok(code.includes(r.call.replace("destination",'"'+path+'.'+ext+'"')))
        }
      }
    }
  }
}
console.log(checks,"bars, corresponding code and intervals checked")
