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
assert.deepEqual(buttons.map(b=>b.dataset.key), ["cube","map","m17","bass"])
const nodes = {
  "#timings": {textContent:payload}, "#about": {}, "#controls":element(),
  section:element(), "#other":{},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "button" ? buttons : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1], {document}, {timeout:1000})
assert.equal(buttons[0]["aria-pressed"], "true")
for (const i of [0,1,2,3,0]) {
  const button = buttons[i]
  button.click()
  const key = button.dataset.key
  const rows = records[key]
  assert.equal(rows.length, [5,5,2,3][i])
  for (const enabled of [true,false]) {
    nodes["#controls"].checked = enabled
    nodes["#controls"].change()
    buttons.forEach((b,k)=>assert.equal(b["aria-pressed"],String(k===i)))
    assert.equal(nodes.section.children.length,rows.length)
    assert.equal(nodes["#other"].hidden,!enabled)
    if(key==="bass") assert(nodes["#other"].textContent.includes("NumPy changes the code"))
    nodes.section.children.forEach((row,k) => {
      const v = rows[k]
      const times = [v.times.stock, v.times.current]
      if(enabled) times.push(v.times.control, v.times[key==="bass"?"array":"copies"])
      const max = Math.max(...times)
      const detail = row.children.at(-1)
      assert.equal(row.children.length,times.length+1)
      row.children.slice(0,-1).forEach((bar,index) => {
        const x = times[index]
        const text = max<1 ? (1000*x).toFixed(2)+" µs" : max>=1000 ?
          (x/1000).toFixed(3)+" s" : x.toFixed(3)+" ms"
        assert(bar["aria-label"].endsWith(" "+text))
        assert(bar.innerHTML.includes("width:"+100*x/max+"%"))
      })
      assert(row.innerHTML.includes(v.name))
      if(v.stable){
        assert(row.innerHTML.includes(v.stock[0].toFixed(2)+"×"))
        assert(detail.innerHTML.includes(v.stock.slice(1).map(x=>x.toFixed(3)).join("–")+"×"))
      }else{
        assert(row.innerHTML.includes("Withheld"))
        assert(!row.innerHTML.includes("×"))
      }
      assert.equal(row.innerHTML.includes("No clear gain"),v.decision==="Inconclusive")
      const code = detail.children[0].textContent
      if(key==="bass"){
        assert(code.includes("--scope wcs-axes"))
        assert.equal(code.split("--tier "+v.task).length,3)
      }else{
        assert(code.includes("with rt.accelerate_wcs_axes():"))
        assert.equal(code.split(v.call).length,3)
      }
    })
  }
}
