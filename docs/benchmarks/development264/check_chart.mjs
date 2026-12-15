// Execute the embedded script offline and compare every bar to its recorded time.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("results.html", import.meta.url), "utf8");
const samples = html.split('id="samples">')[1].split("</script>")[0];
const inputs = JSON.parse(samples);
const nodes = {};
const document = {
  getElementById(id) {
    assert.ok(html.includes('id="' + id + '"'));
    return nodes[id] ??= {
      textContent: id === "samples" ? samples : "",
      setAttribute(key, value) { this[key] = value; },
    };
  },
};
runInNewContext(html.split("<script>")[1].split("</script>")[0], { document });
assert.equal(nodes.lens["aria-pressed"], "true");
const expected = {
  lens: "2.94×  /  3.01×", hi: "1.33×", hhli: "1.00×", medium: "15.03×", large: "13.15×",
};
for (const key of [...Object.keys(expected), "lens"]) {
  nodes[key].onclick();
  assert.equal(nodes[key]["aria-pressed"], "true");
  assert.equal(nodes.ratio.textContent, expected[key]);
  for (const alt of Object.keys(expected)) {
    if (alt !== key) assert.equal(nodes[alt]["aria-pressed"], "false");
  }
  const times = inputs[key].flatMap(pair => pair.slice(1));
  const widths = Array.from(nodes.rows.innerHTML.matchAll(/width:([\d.]+)%/g), m => Number(m[1]));
  assert.equal(widths.length, times.length);
  assert.doesNotMatch(nodes.rows.innerHTML, /NaN|undefined|Infinity/);
  assert.deepEqual(widths, times.map(t => 100 * t / Math.max(...times)));
}
console.log("Five views checked against recorded samples.");
