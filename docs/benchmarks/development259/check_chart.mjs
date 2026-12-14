// Run from Node without network access. Check generated data, controls and marks.
import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { runInNewContext } from "node:vm";

const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const code = read("results.html").split("<script>")[1].split("</script>")[0];
const expected = JSON.parse(read("summary.json"));
const follow = JSON.parse(read("relabel.json"));
assert.equal(follow.length, 18);
assert.equal(expected.length, 54);
const tabs = { children: [], appendChild(node) { this.children.push(node); } };
const base = { children: [], appendChild(node) { this.children.push(node); } };
const records = { tabs, base, legend: {}, rows: {}, summary: {}, note: {} };
const document = {
  getElementById(id) { return records[id]; },
  createElement(tag) {
    assert.equal(tag, "button");
    return { dataset: {}, setAttribute(key, val) { this[key] = val; } };
  },
};
const context = { document };
runInNewContext(code + "\nglobalThis.chartData=JSON.stringify([data,followup])", context);
assert.deepEqual(JSON.parse(context.chartData), [expected, follow]);
assert.equal(tabs.children.length, 6);
assert.equal(base.children.length, 3);
const num = x => x.toLocaleString("en-US", {maximumFractionDigits: 2});
for (const option of base.children) {
  option.onclick();
  const third = option.dataset.key === "relabel";
  const mode = third ? "ratio" : option.dataset.key;
  assert.equal(tabs.children.filter(el => !el.hidden).length, third ? 2 : 6);
  assert.equal(option["aria-pressed"], "true");
  for (const item of tabs.children) {
    if(item.hidden) continue;
    item.onclick();
    assert.equal(tabs.children.filter(x => x["aria-pressed"] === "true").length, 1);
    assert.equal(item["aria-pressed"], "true");
    const matching = (third ? follow : expected).filter(x => x.stage === item.dataset.key);
    assert.equal(matching.length, 6);
    const html = records.rows.innerHTML;
    assert.doesNotMatch(html, /undefined|NaN|Infinity/);
    for (const css of ["point", "ci", "tick target"]) {
      assert.equal(html.split('class="' + css + '"').length, 7);
    }
    for (const value of html.matchAll(/(?:left|width):([\d.-]+)%/g)) {
      assert(Number(value[1]) >= 0 && Number(value[1]) <= 100);
    }
    for (const r of matching) {
      assert(html.includes(num(r[mode]) + "×"));
      const [lo, hi] = r[mode + "_ci"];
      assert(html.includes(num(lo) + "–" + num(hi)));
    }
    const count = matching.filter(r => mode === "ratio" && !third ? r.qualifies : r[mode + "_ci"][0] > 1).length;
    assert(records.summary.textContent.startsWith(count + " of 6"));
    assert(records.note.textContent.length > 20);
    assert(records.legend.textContent.includes("95%"));
  }
}
console.log("Main and paired comparisons, 84 points and 84 intervals checked.");
