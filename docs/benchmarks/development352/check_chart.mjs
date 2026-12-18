// Exercise the embedded script, including both baseline buttons, without a network.
import assert from "node:assert/strict"
import {readFileSync} from "node:fs"
import {runInNewContext} from "node:vm"

const html = readFileSync(new URL("./compare.html", import.meta.url), "utf8")
const data = html.match(/<script id="measurements" type="application\/json">(.+?)<\/script>/s)[1]
const values = JSON.parse(data)
assert.equal(values.length, 9)

function element() {
  return {
    children: [],
    append(child) { this.children.push(child) },
    replaceChildren() { this.children.length = 0 },
    setAttribute(name, value) { this[name] = value },
    addEventListener(name, handler) { this[name] = handler },
  }
}
const menus = Array.from(html.matchAll(/<nav [^>]+>(.+?)<\/nav>/gs), ([,body]) => {
  const buttons = Array.from(body.matchAll(/<button [^>]+>(.+?)<\/button>/g), ([,text]) =>
    Object.assign(element(), {textContent:text}))
  return {buttons, querySelectorAll: () => buttons}
})
assert.deepEqual(menus.map(m => m.buttons.length), [3, 2])
const nodes = {
  "#measurements": {textContent:data},
  "#original": {},
  "#second": {textContent:html.match(/id="second">([^<]+)/)[1]},
  main: {classList: {toggle(key, enabled) { this[key] = enabled }}},
  section: element(), pre: {}, footer: {},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "nav" ? menus : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1], {document}, {timeout:1000})
assert.equal(nodes.section.children.length, 3)
const format = x => x < 1 ? (1000*x).toFixed(2)+" ms" : x.toFixed(3)+" s"

for (const [i, clock] of menus[0].buttons.entries()) {
  clock.click()
  for (const [j, baseline] of menus[1].buttons.entries()) {
    baseline.click()
    assert.equal(nodes.main.classList.prior, j === 1)
    assert.equal(nodes["#original"].textContent, baseline.textContent)
    for (const [k, menu] of menus.entries()) {
      menu.buttons.forEach((b, n) => assert.equal(b["aria-pressed"], String(n === [i,j][k])))
    }
    const code = nodes.pre.textContent
    assert.equal(code.includes("bounded_roundtrip=False"), j === 1)
    assert(code.includes("bounded_roundtrip=True"))
    assert.equal(code.split("reproject_interp((image, detector), target, shape_out=shape)").length, 3)
    assert.equal(nodes.section.children.length, 3)
    nodes.section.children.forEach((row, k) => {
      const v = values[i*3+k]
      const [speed, low, high] = j ? v.extra : v.stock
      assert(row.innerHTML.includes(v.title))
      assert(row.innerHTML.includes(speed.toFixed(2)+"×"))
      assert(row.innerHTML.includes(low.toFixed(2)+"–"+high.toFixed(2)+"×"))
      const verdict = j ? v.incremental : v.decision
      assert.equal(row.innerHTML.includes("No clear gain"), verdict === "Inconclusive")
      const times = [v.times[2*j], v.times[3]]
      assert.equal(row.children.length, 2)
      row.children.forEach((bar, n) => {
        const width = Number(bar.innerHTML.match(/width:([0-9.]+)%/)[1])
        assert(Math.abs(width - 100*times[n]/Math.max(...times)) < 1e-10)
        assert(bar.innerHTML.includes(format(times[n])))
        assert(bar["aria-label"].startsWith(n ? nodes["#second"].textContent : baseline.textContent))
      })
    })
  }
}
console.log("Checked all 18 M17 comparisons across six interactive views")
