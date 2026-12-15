// Check displayed measurements and controls against the individual records.
import {strict as assert} from "node:assert";
import {readFileSync} from "node:fs";
import {runInNewContext} from "node:vm";

const read = f => readFileSync(new URL(f, import.meta.url),"utf8");
const page = read("results.html");
const data = page.split('id="data">')[1].split("</script>")[0];
const archive = JSON.parse(read("measurements.json"));
const fields = {data:{textContent:data}, case:{value:"adapted"}, metric:{value:"seconds"}};
let buttons=[];
fields.rows={
  get innerHTML(){return this.markup;},
  set innerHTML(html){
    this.markup=html;
    buttons=[...html.matchAll(/data-arm="(\w+)"/g)].map(m=>({
      dataset:{arm:m[1]},
      setAttribute(k,v){this[k]=v;}
    }));
  },
  querySelectorAll(selector){assert.equal(selector,"button");return buttons;}
};
const document={getElementById(id){
  assert.ok(page.includes('id="'+id+'"'));
  return fields[id] ??= {};
}};
runInNewContext(page.split("<script>")[1].split("</script>")[0],{document});
const median = a => {
  const s=[...a].sort((x,y)=>x-y);
  return (s[s.length/2-1]+s[s.length/2])/2;
};
let points=0,selections=0;
for(const name of ["adapted","medium","large","super"]){
  fields.case.value=name;
  fields.case.onchange();
  const group=archive.cases[name];
  const times=group.samples.filter(s=>s.job[1]>0);
  const values=arm=>times.filter(s=>s.job[2]===arm).map(s=>s.elapsed_ns);
  const ref=median(values("stock"));
  const gain=median(values("previous"))/median(values("scope"));
  for(const metric of ["seconds","mib"]){
    fields.metric.value=metric;
    fields.metric.onchange();
    const wall=metric==="seconds";
    const html=fields.rows.innerHTML;
    assert.ok(!/undefined|NaN/.test(html));
    assert.equal(buttons.length,name==="adapted"?4:5);
    assert.equal(fields.update.textContent,gain.toFixed(2)+"×");
    for(const [i,button] of buttons.entries()){
      const arm=button.dataset.arm;
      const samples=times.filter(s=>s.job[2]===arm);
      const ns=values(arm);
      const sec=median(ns)/1e9;
      const mib=Math.max(...samples.map(s=>s.peak_kib))/1024;
      const segment=html.split("</button>")[i];
      assert.ok(segment.includes('class="val">'+(wall?sec.toFixed(2):mib.toFixed(0))+'<span'));
      const dots=[...segment.matchAll(/title="Round (\d+) · ([\d.]+) s"/g)];
      assert.equal(dots.length,wall?samples.length:0);
      dots.forEach((dot,j)=>{
        assert.equal(+dot[1],samples[j].job[1]);
        assert.equal(dot[2],(ns[j]/1e9).toFixed(4));
        points++;
      });
      button.onclick();
      assert.equal(button["aria-pressed"],"true");
      assert.equal(buttons.filter(b=>b["aria-pressed"]==="true").length,1);
      assert.equal(fields.speed.textContent,(ref/median(ns)).toFixed(2)+"×");
      assert.match(fields.interval.textContent,/^\d+\.\d\d–\d+\.\d\d×$/);
      selections++;
    }
  }
}
assert.equal(points,182);
assert.equal(selections,38);
console.log("Verified 38 workload, metric and arm selections against all 182 timing records.");
