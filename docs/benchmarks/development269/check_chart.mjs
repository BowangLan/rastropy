// Exercise every selector state and compare the plotted data with all timed workers.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = file => readFileSync(new URL(file, import.meta.url), "utf8");
const html = read("results.html");
const data = JSON.parse(read("measurements.json"));
const fields = {
  tier: { value: "super" },
  samples: { textContent: html.split('id="samples">')[1].split("</script>")[0] },
  panel: {},
};
const document = { getElementById(id) {
  assert.ok(html.includes('id="' + id + '"'));
  return fields[id];
}};
runInNewContext(html.split("<script>")[1].split("</script>")[0], { document });
assert.ok(html.includes('<option value="super" selected>'));
const median = times => [...times].sort((a, b) => a - b)[3];
for (const tier of ["super", "medium", "large"]) {
  assert.ok(html.includes('<option value="' + tier + '"'));
  if (tier !== "super") {
    fields.tier.value = tier;
    fields.tier.onchange();
  }
  const text = fields.panel.innerHTML;
  const summary = JSON.parse(fields.samples.textContent).find(row => row.tier === tier);
  const dots = [...text.matchAll(/title="Round (\d+) · ([\d.]+) s"/g)];
  assert.equal(dots.length, 21);
  const times = [];
  for (const [i, arm] of ["stock", "control", "reuse"].entries()) {
    const group = data.samples.filter(s => s.round && s.tier === tier && s.arm === arm);
    assert.equal(group.length, 7);
    const values = group.map(s => s.elapsed_ns);
    times.push(median(values));
    assert.deepEqual(summary.times[i], values);
    assert.equal(summary.first[i], median(group.map(s => s.stages_ns[0])));
    assert.equal(summary.last[i], median(group.map(s => s.stages_ns.at(-1))));
    const peak = Math.max(...group.map(s => s.peak_kib)) / 1024;
    assert.ok(text.includes(">" + (times[i] / 1e9).toFixed(3) + " s</span>"));
    assert.ok(text.includes(">" + peak.toFixed(1) + " MiB</span>"));
    group.forEach((s, j) => {
      const dot = dots[7 * i + j];
      assert.equal(Number(dot[1]), s.round);
      assert.equal(dot[2], (s.elapsed_ns / 1e9).toFixed(4));
    });
    if (arm === "reuse") {
      assert.deepEqual(summary.route, group[0].route);
      assert.ok(text.includes(summary.route.hits + " reused"));
    }
  }
  assert.ok(text.includes((times[0] / times[2]).toFixed(3) + "× · " + summary.outcome));
  assert.ok(text.includes("A / B &nbsp; " + (times[0] / times[1]).toFixed(3)));
  for (const interval of [summary.ci, summary.noise]) {
    assert.ok(text.includes(interval.map(x => x.toFixed(3)).join("–")));
  }
}
console.log("Verified all three M17 selections, 63 timed samples and peak RSS values.");
