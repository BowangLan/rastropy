// Exercise both tabs at each data size without fetching any dependencies.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("results.html", import.meta.url), "utf8");
const raw = JSON.parse(readFileSync(new URL("measurements.json", import.meta.url), "utf8"));
const nodes = {};
const document = {
  getElementById(id) {
    assert.ok(html.includes('id="' + id + '"'));
    return nodes[id] ??= {
      textContent: id === "samples" ? html.split('id="samples">')[1].split("</script>")[0] : "",
      setAttribute(k, v) { this[k] = v; },
      getAttribute(k) { return this[k]; },
      value: "medium",
    };
  },
};
runInNewContext(html.split("<script>")[1].split("</script>")[0], {document});
for (const tier of ["medium", "large", "super"]) {
  nodes.tier.value = tier;
  nodes.tier.onchange();
  for (const tab of ["map", "grid"]) {
    nodes[tab].onclick();
    assert.equal(nodes[tab]["aria-pressed"], "true");
    const output = nodes.guide.innerHTML + nodes.rows.innerHTML;
    assert.equal(output.match(/<section>/g).length, 2);
    const records = raw.records.filter(r =>
      r.case === "photutils_aperture" || (r.tier===tier && r.case===(tab==="map" ? "gaussian_catalog" : "gaussian_grid")));
    const times = records.flatMap(r => Object.values(r.timings));
    const dots = [...output.matchAll(/title="Round (\d) · ([\d.]+) ms"/g)];
    assert.equal(dots.length, 7 * times.length);
    times.forEach((t,i) => {
      assert.ok(output.includes(">" + (1000*t.median_seconds).toFixed(2) + " ms<"));
      t.seconds.forEach((v,j) => {
        const dot = dots[i*7+j];
        assert.equal(Number(dot[1]), j+1);
        assert.equal(dot[2], (v*1000).toFixed(2));
      });
    });
    records.forEach(r => assert.ok(output.includes(
      r.speedup.toFixed(2) + "× · " + r.performance_verdict)));
  }
}
console.log("Verified six chart views and all round times.");
