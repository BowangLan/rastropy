// Exercise the local selectors, including every timing point in the archive.
import assert from 'node:assert/strict';
import {readFileSync} from 'node:fs';
import {runInNewContext} from 'node:vm';

const page = readFileSync(new URL('results.html',import.meta.url),'utf8');
const content = page.match(/id="records">([^<]+)<\/script>/)[1];
const records = JSON.parse(content);
const script = page.match(/<script>([\s\S]+)<\/script>/)[1];
const select = value => ({
  value, addEventListener(event, callback){
    assert.equal(event,'change');
    this.update = callback;
  }
});
const nodes = {
  clock:select('Notebook'), tier:select('super'),
  records:{textContent:content}, kepler:{}, survey:{}
};
runInNewContext(script,{document:{getElementById:id=>nodes[id]}},{timeout:2000});
for(const [menu,id,options,count] of [
  ['clock','kepler',['Notebook','All cells','Search cells'],15],
  ['tier','survey',['medium','large','super'],32]
]){
  for(const value of options){
    nodes[menu].value = value;
    nodes[menu].update();
    const text = nodes[id].innerHTML;
    assert.equal(text.match(/<i style=/g).length,count);
    const rows=records.filter(row=>row.name===value);
    const trial=rows.find(r=>r.arm==='candidate'||(r.base==='stock'&&r.arm==='current'));
    assert(text.includes(trial.ratio.toFixed(2)+'×'));
    assert.equal(text.includes('Inconclusive'),rows[0].status==='unstable');
    assert(!/undefined|Infinity|NaN/.test(text));
    for(const match of text.matchAll(/(?:width|left):([\d.]+)%/g)) {
      assert(Number(match[1])>=0 && Number(match[1])<=100);
    }
  }
}
console.log('All six clock and survey selections agree with the timing records.');
