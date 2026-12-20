// Exercise every selection and label in the standalone chart with a minimal DOM.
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
const menus = Array.from(html.matchAll(/<nav [^>]+>(.+?)<\/nav>/gs), ([,body]) => {
  const buttons = Array.from(body.matchAll(/<button([^>]*)>(.+?)<\/button>/g), ([,attrs,text]) =>
    Object.assign(element(), {textContent:text, dataset:{key:attrs.match(/data-key="(\w+)"/)?.[1]}}))
  return {buttons, querySelectorAll: () => buttons}
})
const [jobs, bases] = menus
assert.deepEqual(jobs.buttons.map(b=>b.dataset.key), ["medium","large","super"])
assert.equal(bases.buttons.length, 2)
const nodes = {
  "#timings": {textContent:payload}, "#about": {}, ".base": {}, ".now": {}, "#scope": {},
  main: {classList: {toggle(key, enabled) { this[key] = enabled }}},
  section: element(), pre: {}, footer: {},
}
const document = {
  querySelector: key => nodes[key],
  querySelectorAll: key => key === "nav" ? menus : [],
  createElement: element,
}
runInNewContext(html.match(/<script>(.+?)<\/script>/s)[1], {document}, {timeout:1000})
assert.equal(jobs.buttons[0]["aria-pressed"], "true")
const format = x => x < 1000 ? x.toFixed(3)+" ms" : (x/1000).toFixed(3)+" s"
for (const i of [0,1,2,0]) {
  const button = jobs.buttons[i]
  button.click()
  const rows = records[button.dataset.key]
  assert.equal(rows.length, 4)
  for (let j=0; j<2; j++) {
    bases.buttons[j].click()
    assert.equal(nodes.main.classList.prior, !!j)
    menus.forEach((menu,k) => menu.buttons.forEach((b,n) =>
      assert.equal(b["aria-pressed"], String(n === [i,j][k]))))
    assert.equal(nodes.section.children.length, rows.length)
    const code = nodes.pre.textContent
    assert(code.split("\n").length >= 9)
    assert.equal(code.split("rt.accelerate_jackknife()").length,2+j)
    assert(code.includes("from astropy import stats"))
    assert.equal(code.split("stats.jackknife_stats(offsets, np.std)").length,3)
    nodes.section.children.forEach((row,k) => {
      const value=rows[k]
      const [mid,low,high]=j ? value.prior : value.stock
      const status=j ? value.incremental : value.decision
      assert(row.innerHTML.includes(value.name))
      assert(!row.innerHTML.includes("100.0% less time"))
      if (mid > 2000) assert(row.innerHTML.includes("&gt;99.9% less time"))
      if(status==="Unstable") {
        assert(row.innerHTML.includes("Withheld") && !row.innerHTML.includes("×"))
      } else {
        assert(row.innerHTML.includes(mid.toFixed(2)+"×"))
        assert(row.innerHTML.includes(low.toFixed(2)+"–"+high.toFixed(2)+"×"))
      }
      assert.equal(row.innerHTML.includes("No clear gain"),status==="Inconclusive")
      const times=[j ? value.times.prior : value.times.stock,value.times.current]
      assert.equal(row.children.length,2)
      row.children.forEach((bar,index) => {
        assert(bar["aria-label"].endsWith(format(times[index])))
        assert(bar.innerHTML.includes("width:"+100*times[index]/Math.max(...times)+"%"))
      })
    })
  }
}
