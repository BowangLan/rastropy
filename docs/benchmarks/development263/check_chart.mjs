// Offline controls and data checks for all views of the generated plot.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = (name) => readFileSync(new URL(name, import.meta.url), "utf8");
const cases = JSON.parse(read("summary.json"));
const html = read("results.html");
const nodes = {};
const document = {
  getElementById(id) {
    assert.ok(html.includes('id="' + id + '"'));
    return nodes[id] ??= { setAttribute(name, value) { this[name] = value; } };
  }
};
runInNewContext(html.split("<script>")[1].split("</script>")[0], { document });
const num = n => n.toLocaleString("en-US",{maximumFractionDigits:2});
for (const metric of ["total", "transform", "cpu", "total"]) {
  nodes[metric].onclick();
  assert.equal(nodes[metric]["aria-pressed"], "true");
  const marks = nodes.rows.innerHTML;
  assert.equal(marks.match(/class="point"/g).length, 6);
  assert.equal(marks.match(/class="range"/g).length, 6);
  assert.doesNotMatch(marks, /NaN|undefined|Infinity/);
  for (const [_, percentage] of marks.matchAll(/(?:left|width):([\d.-]+)%/g)) {
    assert.ok(Number(percentage) >= 0 && Number(percentage) <= 100);
  }
  let count = 0;
  for (const sample of cases) {
    const r = sample[metric];
    assert.ok(marks.includes(num(sample.rows) + " rows"));
    for (const role of ["C", "L"]) {
      assert.ok(marks.includes(num(r[role].ratio) + "×"));
      assert.ok(marks.includes(r[role].ratio_ci.map(num).join("–")));
      if (r[role].clears_threshold) ++count;
    }
  }
  assert.ok(nodes.note.textContent.includes(metric === "total" ? count + " of 6" : "Diagnostic only"));
}
console.log("All chart views agree with the audited records.");
