// Exercise all nine panel states against the individually recorded workers.
import { strict as assert } from "node:assert";
import { readFileSync } from "node:fs";
import { runInNewContext } from "node:vm";

const read = file => readFileSync(new URL(file, import.meta.url), "utf8");
const html = read("results.html");
const archive = JSON.parse(read("measurements.json"));
const fields = {
  data: { textContent: html.split('id="data">')[1].split("</script>")[0] },
  tier: { value: "super" }, metric: { value: "ns" }, panel: {},
};
const document = { getElementById(id) {
  assert.ok(html.includes('id="' + id + '"'));
  return fields[id];
}};
runInNewContext(html.split("<script>")[1].split("</script>")[0], {document});
const median = values => {
  const v = [...values].sort((a,b) => a-b);
  return (v[4]+v[5])/2;
};
const number = (n,f=2) => n.toLocaleString("en-US",
  {maximumFractionDigits:f,minimumFractionDigits:f});
const time = n => n < 1e9 ? number(n/1e6)+" ms" : number(n/1e9)+" s";
const arms = ["stock","control","scope","local","unique"];
for(const tier of ["super","medium","large"]){
  fields.tier.value=tier;
  fields.tier.onchange();
  const summary=JSON.parse(fields.data.textContent).find(r=>r.tier===tier);
  for(const metric of ["ns","cpu","memory"]){
    fields.metric.value=metric;
    fields.metric.onchange();
    const text=fields.panel.innerHTML;
    assert.ok(!text.includes("NaN") && !text.includes("undefined"));
    assert.ok(text.includes(summary.epochs+" distinct observation times"));
    const dots=[...text.matchAll(/title="Round (\d+) · ([\d.]+) ms"/g)];
    assert.equal(dots.length,metric==="ns"?50:0);
    const speed=[];
    for(const [i,arm] of arms.entries()){
      const group=archive.samples.filter(s=>s.tier===tier && s.arm===arm);
      assert.equal(group.length,10);
      const ns=group.map(s=>s.elapsed_ns);
      assert.deepEqual(summary.ns[i],ns);
      speed.push(median(ns));
      const peak=Math.max(...group.map(s=>s.peak_kib))/1024;
      const label=metric==="memory"?number(peak,1)+" MiB":
        time(metric==="cpu"?median(group.map(s=>s.cpu_ns)):speed[i]);
      assert.ok(text.includes(">"+label+"</span>"));
      if(i>0){
        assert.equal(summary.ratio[i][0],speed[0]/speed[i]);
        assert.ok(text.includes(number(speed[0]/speed[i],i===1?3:2)+"×"));
        assert.ok(text.includes(summary.outcomes[i]));
      }
      if(metric==="ns"){
        ns.forEach((v,j)=>{
          const dot=dots[i*10+j];
          assert.equal(Number(dot[1]),group[j].round);
          assert.equal(dot[2],(v/1e6).toFixed(4));
        });
      }
    }
  }
}
console.log("Verified all nine selections, 150 samples, CPU times, peak RSS and speed ratios.");
