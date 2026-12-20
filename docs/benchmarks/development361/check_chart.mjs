// Execute the standalone chart against a minimal DOM, including all controls.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html = readFileSync(new URL("./compare.html", import.meta.url), "utf8")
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
assert.deepEqual(buttons.map(b=>b.dataset.key), ["positions","catalog","table"])
const nodes = {
  "#timings": {textContent:payload}, "#about": {},
  "#arrays":element(), "#repeat":element(), section:element(), "#hint":{},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "button" ? buttons : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1],{document},{timeout:1000})
const expectedCount = [24,20,16]
assert.equal(buttons[0]["aria-pressed"], "true")
for (const i of [0,1,2,0]) {
  buttons[i].click()
  const key = buttons[i].dataset.key
  assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1)
  assert.equal(buttons[i]["aria-pressed"],"true")
  assert.ok(nodes["#about"].textContent)
  const rows = records[key]
  assert.deepEqual(rows.map(r=>r.rounds),expectedCount)
  for (const mask of [0,1,2,3,0]) {
    nodes["#arrays"].checked = Boolean(mask&1)
    nodes["#arrays"].change()
    nodes["#repeat"].checked = Boolean(mask&2)
    nodes["#repeat"].change()
    assert.equal(nodes["#hint"].hidden,!(mask&1))
    const articles = nodes.section.children
    assert.equal(articles.length,rows.length)
    for (const [j,v] of rows.entries()) {
      const article=articles[j]
      const arms=["stock","current"]
      if(mask&1) arms.push("array")
      if(mask&2) arms.push("control")
      assert.equal(article.children.length,arms.length+1)
      assert.ok(article.innerHTML.includes(v.stable?v.stock[0].toFixed(2)+"×":"Withheld"))
      assert.ok(article.innerHTML.includes(v.detail))
      const max=Math.max(...arms.map(k=>v.times[k]))
      for (const [index,k] of arms.entries()){
        const bar=article.children[index]
        const t=v.times[k]
        const stamp=t>=1000?(t/1000).toFixed(3)+" s":t.toFixed(3)+" ms"
        assert.equal(bar.className,"bar "+k)
        assert.ok(bar["aria-label"].includes(stamp))
        assert.ok(bar.innerHTML.includes(stamp))
        assert.ok(bar.innerHTML.includes("width:"+100*t/max+"%"))
      }
      const details=article.children.at(-1)
      assert.ok(details.innerHTML.includes(v.rounds+" rounds"))
      assert.ok(details.innerHTML.includes(v.control[1].toFixed(2)))
      if(v.stable)assert.ok(details.innerHTML.includes(v.stock[2].toFixed(2)))
      const code=details.children[0].textContent
      if(key==="catalog"){
        assert.ok(code.includes("--scope angle-lists"))
        assert.ok(code.includes("--size "+v.task))
        assert.equal(code.includes("--array"),Boolean(mask&1))
      }else{
        assert.ok(code.includes("with rastropy.accelerate_angle_lists():"))
        assert.equal(code.split(v.call).length,3)
        assert.equal(code.includes("_array"),Boolean(mask&1))
      }
    }
  }
}
console.log("Verified ZTF chart values, intervals, calls and all display options")
