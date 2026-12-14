// Run from Node without network access. Check generated data, controls and marks.
import { readFileSync } from "node:fs";
import { strict as assert } from "node:assert";
import { runInNewContext } from "node:vm";

const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const code = read("results.html").split("<script>")[1].split("</script>")[0];
const expected = JSON.parse(read("summary.json"));
assert.equal(expected.length, 36);
const tabs = { children: [], appendChild(node) { this.children.push(node); } };
const records = { tabs, rows: {}, summary: {}, note: {} };
const document = {
  getElementById(id) { return records[id]; },
  createElement(tag) {
    assert.equal(tag, "button");
    return { dataset: {}, setAttribute(key, val) { this[key] = val; } };
  },
};
const context = { document };
runInNewContext(code + "\nglobalThis.chartData=JSON.stringify(data)", context);
assert.deepEqual(JSON.parse(context.chartData), expected);
assert.equal(tabs.children.length, 4);
for (const item of tabs.children) {
  item.onclick();
  assert.equal(tabs.children.filter(x => x["aria-pressed"] === "true").length, 1);
  assert.equal(item["aria-pressed"], "true");
  const matching = expected.filter(x => x.stage === item.dataset.stage);
  assert.equal(matching.length, 9);
  const html = records.rows.innerHTML;
  assert.doesNotMatch(html, /undefined|NaN|Infinity/);
  for (const css of ["point", "ci", "tick target"]) {
    assert.equal(html.split('class="' + css + '"').length, 10);
  }
  for (const value of html.matchAll(/(?:left|width):([\d.-]+)%/g)) {
    assert(Number(value[1]) >= 0 && Number(value[1]) <= 100);
  }
  for (const r of matching) {
    assert(html.includes(r.ratio.toLocaleString("en-US", {maximumFractionDigits:2}) + "×"));
  }
  const primary = item.dataset.stage === "file_to_table";
  const count = matching.filter(r => primary ? r.qualifies : r.stable).length;
  assert(records.summary.textContent.includes(count + " of 9"));
  assert(records.note.textContent.length > 20);
}
console.log("Four operations, 36 points and 36 intervals checked.");
