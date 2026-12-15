import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import vm from "node:vm";

const page = readFileSync(new URL("results.html", import.meta.url), "utf8");
const text = page.split('id="records">')[1].split('</script>')[0];
const rows = JSON.parse(text);
const source = page.split("<script>")[1].split("</script>")[0];
const nodes = {records: {textContent: text}, caption: {}, panel: {}, workload: {
  addEventListener(type, fn) { assert.equal(type, "change"); this.change=fn; }
}};
vm.runInNewContext(source, {document: {getElementById: id=>nodes[id]}}, {timeout:1000});
assert.equal(rows.length, 4);
assert.ok(nodes.panel.innerHTML.includes("Both scopes"));
for(const [index, row] of rows.entries()){
  const menu=nodes.workload;
  assert.ok(menu.innerHTML.includes(row.title));
  menu.value=String(index);
  menu.change();
  const html=nodes.panel.innerHTML;
  assert.ok(!/NaN|Infinity|undefined/.test(html));
  assert.equal(html.match(/<article>/g).length, row.comparisons.length - 1);
  assert.ok(nodes.caption.textContent.startsWith(String(row.rounds)));
  assert.equal(html.includes("Timing control passed"),row.comparisons[0].decision==="Stable");
  for(const r of row.comparisons.slice(1)){
    assert.ok(html.includes(r.label));
    assert.ok(html.includes(r.ratio.toFixed(2)+"×"));
    assert.ok(html.includes(r.low.toFixed(2)+"–"+r.high.toFixed(2)+"×"));
  }
}
console.log("All four comparisons verified");
