// Render the guide and all six solar choices, and compare every point to the archive.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const html=readFileSync(new URL("results.html",import.meta.url),"utf8");
const data=JSON.parse(readFileSync(new URL("measurements.json",import.meta.url),"utf8"));
const fields={work:{value:"solar_continuum"},size:{value:"super"},guide:{},solar:{},
              samples:{textContent:html.split('id="samples">')[1].split("</script>")[0]}};
const document={getElementById(id){
  assert.ok(html.includes('id="'+id+'"'));
  return fields[id];
}};
runInNewContext(html.split("<script>")[1].split("</script>")[0],{document});
function check(panel,row) {
  const text=fields[panel].innerHTML;
  assert.ok(text.includes(row.speedup.toFixed(2)+"× · "+row.performance_verdict));
  assert.ok(text.includes("Stock ratio "+row.aa_ratio.toFixed(3)));
  assert.ok(text.includes(row.elements.toLocaleString("en-US")+" samples"));
  assert.ok(text.includes(row.speedup_bootstrap_95_interval.map(v=>v.toFixed(2)).join("–")+"×"));
  const dots=[...text.matchAll(/title="Round (\d+) · ([\d.]+) ms"/g)];
  const keys=["astropy","astropy_control","control:numpy","rastropy"];
  assert.equal(dots.length,keys.length*row.repeats);
  keys.forEach((k,i)=>{
    const values=row.timings[k];
    const label=(1000*values.median_seconds).toLocaleString("en-US",{minimumFractionDigits:2,maximumFractionDigits:2});
    assert.ok(text.includes(">"+label+" ms</span>"));
    values.seconds.forEach((s,j)=>{
      const dot=dots[i*row.repeats+j];
      assert.equal(Number(dot[1]),j+1);
      assert.equal(dot[2],(1000*s).toFixed(3));
    });
  });
}
check("guide",data.records[0]);
for(const choice of ["solar_continuum","solar_jacobian"]) {
  fields.work.value=choice;
  fields.work.onchange();
  for(const tier of ["medium","large","super"]) {
    fields.size.value=tier;
    fields.size.onchange();
    check("solar",data.records.find(r=>r.case===choice && r.tier===tier));
  }
}
console.log("Verified all seven panels, selector states and paired samples.");
