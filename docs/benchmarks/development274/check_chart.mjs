// Run each of the nine views and verify the comparison, control and timings.
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const page=fs.readFileSync(new URL("results.html",import.meta.url),"utf8");
const tags=[...page.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)];
assert.equal(tags.length,2);
const data=JSON.parse(tags[0][1]);
class Element {
  constructor(){
    this.children=[];
    this.attributes={};
    this.style={};
  }
  appendChild(node){this.children.push(node)}
  replaceChildren(){this.children=[]}
  setAttribute(name,value){this.attributes[name]=value}
  get pressed(){return this.attributes["aria-pressed"]==="true"}
}
const nodes={};
for(const [,id] of page.matchAll(/\bid="([^"]+)"/g)) nodes[id]=new Element();
nodes.records.textContent=tags[0][1];
const modes=[...page.matchAll(/data-key="([^"]+)"/g)].map(([,key])=>
  Object.assign(new Element(),{dataset:{key}}));
assert.deepEqual(modes.map(x=>x.dataset.key),["A/C","A/D","C/D"]);
const document={
  getElementById:id=>nodes[id],
  createElement:()=>new Element(),
  querySelectorAll:selector=>{assert.equal(selector,"[data-key]");return modes}
};
vm.runInNewContext(tags[1][1],{document});
const rows=nodes.plot.children;
const tiers=["medium","large","super"];
assert.deepEqual(Object.keys(data),tiers);
assert.equal(rows.length,3);
assert.equal(nodes.ticks.children.length,3);
assert(modes[0].pressed && rows[2].pressed);
const descriptions=new Set();
const percent=s=>{assert(s.endsWith("%"));return Number.parseFloat(s)};
for(const m of modes){
  m.onclick();
  descriptions.add(nodes.method.textContent);
  assert.deepEqual(modes.filter(x=>x.pressed),[m]);
  const key=m.dataset.key;
  rows.forEach((r,i)=>{
    r.onclick();
    const d=data[tiers[i]];
    assert.deepEqual(rows.filter(x=>x.pressed),[r]);
    const [lo,mid,hi]=d.ratios[key];
    const [label,lane,result]=r.children;
    assert.equal(result.children[0].textContent,mid.toFixed(2)+"×");
    assert.equal(result.children[1].textContent,lo.toFixed(2)+" – "+hi.toFixed(2));
    assert.equal(nodes.status.textContent,label.children[0].textContent+" · "+key+" · "+(d.decisions[key]==="100×"?"100× threshold met":d.decisions[key]));
    const [a,b,c]=d.ratios["A/B"];
    assert.equal(r.className.includes("inconclusive"),a<0.95 || c>1.05);
    assert(nodes.control.textContent.includes(b.toFixed(3)+"× ["+a.toFixed(3)+", "+c.toFixed(3)+"]"));
    assert(nodes.counts.textContent.includes(d.counts.masked.toLocaleString("en-US")));
    const [range,dot]=lane.children.slice(-2);
    const left=percent(range.style.left);
    const right=left+percent(range.style.width);
    const point=percent(dot.style.left);
    assert(0<=left && left<point && point<right && right<=100);
    const inverse=p=>0.5*600**(p/100);
    for(const [x,y] of [[left,lo],[point,mid],[right,hi]]) assert(Math.abs(inverse(x)-y)<1e-7);
    const stages=["elapsed","setup","read","group","callbacks","select","mib"];
    assert.equal(nodes.times.children.length,stages.length);
    nodes.times.children.forEach((line,j)=>{
      assert.equal(line.children.length,5);
      line.children.slice(1).forEach((cell,k)=>{
        const x=d.times[stages[j]][k];
        if(j===6) assert.equal(cell.textContent,Math.round(x).toLocaleString("en-US"));
        else if(x<0.0005) assert.equal(cell.textContent,"<0.001");
        else assert.equal(cell.textContent,x.toFixed(3));
      });
    });
  });
}
assert.equal(descriptions.size,3);
console.log("Checked all 9 size and program combinations.");
