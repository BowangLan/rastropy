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
assert.deepEqual(buttons.map(b=>b.dataset.key), ["stack","job","select"])
const nodes = {
  "#timings": {textContent:payload}, "#about": {}, ".toggles":{},
  "#project":element(), "#repeat":element(), section:element(), "#hint":{},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "button" ? buttons : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
assert.equal(buttons[0]["aria-pressed"], "true")
for (const i of [0,1,2,0,2,1]) {
  buttons[i].click()
  const key = buttons[i].dataset.key
  assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
  assert.equal(buttons[i]["aria-pressed"],"true")
  const selecting=key==="select"
  for (const mask of [0,1,2,3,0]) {
    nodes["#project"].checked = Boolean(mask&1)
    nodes["#project"].change()
    nodes["#repeat"].checked = Boolean(mask&2)
    nodes["#repeat"].change()
    assert.equal(nodes["#hint"].hidden,!selecting)
    assert.equal(nodes[".toggles"].hidden,selecting)
    const layout=mask&1?"projected":"wide"
    if(!selecting)assert.ok(nodes["#about"].textContent.includes((mask&1?"19":"129")+" columns"))
    const rows = records[selecting?"wide-job":layout+"-"+key]
    const articles = nodes.section.children
    assert.deepEqual(rows.map(r=>r.rounds),[30,24,18])
    assert.equal(articles.length,rows.length)
    for (const [j,v] of rows.entries()) {
      const article=articles[j]
      const arms=selecting?["stock","project"]:["stock","current"]
      if(!selecting && mask&2) arms.push("repeat")
      const other=records["projected-job"][j]
      const score=selecting?v.projection:v
      assert.equal(article.children.length,arms.length+1)
      assert.ok(article.innerHTML.includes(score.stable?score.paired[0].toFixed(2)+"×":"Withheld"))
      assert.ok(article.innerHTML.includes(v.detail))
      const times={...v.times,project:other.times.stock}
      const max=Math.max(...arms.map(k=>times[k]))
      for (const [index,k] of arms.entries()){
        const bar=article.children[index]
        const t=times[k]
        const stamp=max>=1000?(t/1000).toFixed(3)+" s":t.toFixed(3)+" ms"
        assert.equal(bar.className,"bar "+k)
        const label=selecting?(index?"19 columns":"129 columns"):["Astropy","Rastropy","Repeat"][index]
        assert.equal(bar["aria-label"],label+" "+stamp)
        assert.ok(bar.innerHTML.includes(stamp))
        assert.ok(bar.innerHTML.includes("width:"+100*t/max+"%"))
      }
      const details=article.children.at(-1)
      assert.ok(details.innerHTML.includes(v.rounds+" rounds"))
      assert.ok(details.innerHTML.includes(v.control[1].toFixed(3)))
      if(score.stable)assert.ok(details.innerHTML.includes(score.paired[2].toFixed(3)))
      const code=details.children[0].textContent
      assert.equal(code.includes("with rastropy.accelerate_hstack():"),!selecting)
      if(selecting){
        assert.ok(details.innerHTML.includes(other.control[2].toFixed(3)))
        assert.ok(code.includes("project=True")&&code.includes("project=False"))
      }else if(key==="stack"){
        assert.equal(code.split(v.call).length,3)
      }else{
        assert.equal(code.split("project="+(mask&1?"True":"False")).length,3)
        assert.ok(code.includes("original.fits")&&code.includes("fast.fits"))
      }
    }
  }
}
console.log("Verified all DR9 paired clocks, stock projection, controls and disclosure panels")
