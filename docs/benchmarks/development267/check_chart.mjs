// Render both guide series crossed with all detector sizes in a small DOM stub.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const html = readFileSync(new URL("results.html", import.meta.url), "utf8");
const records = JSON.parse(readFileSync(new URL("measurements.json", import.meta.url), "utf8")).records;
const fields = {series:{value:"31"}, size:{value:"super"}, guide:{}, observed:{},
  samples:{textContent:html.split('id="samples">')[1].split("</script>")[0]}};
const document = {
  getElementById(id) {
    assert.ok(html.includes('id="' + id + '"'));
    return fields[id];
  }
};
runInNewContext(html.split("<script>")[1].split("</script>")[0], {document});
function checkPanel(panel, record) {
  const output = fields[panel].innerHTML;
  assert.ok(output.includes(record.speedup.toFixed(2) + "× · " + record.performance_verdict));
  assert.ok(output.includes("Stock ratio " + record.aa_ratio.toFixed(3)));
  assert.ok(output.includes(record.fixture.shape.join(" × ")));
  const samples = [...output.matchAll(/title="Round (\d+) · ([\d.]+) ms"/g)];
  const arms = ["astropy","astropy_control","rastropy"];
  if (panel === "observed") arms.push("control:single_scipy");
  assert.equal(samples.length, arms.length*record.repeats);
  arms.forEach((k,i) => {
    const t = record.timings[k];
    assert.ok(output.includes(">" + (1000*t.median_seconds).toFixed(2) + " ms<"));
    t.seconds.forEach((s,j) => {
      const dot = samples[i*record.repeats+j];
      assert.equal(Number(dot[1]), j+1);
      assert.equal(dot[2], (1000*s).toFixed(2));
    });
  });
}
for (const n of [7,31]) {
  fields.series.value = String(n);
  fields.series.onchange();
  for (const tier of ["medium","large","super"]) {
    fields.size.value = tier;
    fields.size.onchange();
    checkPanel("guide", records.find(r=>r.case==="ccdproc_reduction" && r.repeats===n));
    checkPanel("observed", records.find(r=>r.case==="lfc_cosmicray" && r.tier===tier));
  }
}
console.log("Checked both series and all detector sizes against the original rounds.");
