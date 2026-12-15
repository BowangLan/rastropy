// Exercise all three clocks and size selectors using only Node's standard library.
import assert from "node:assert/strict";
import fs from "node:fs";
import vm from "node:vm";

const page = fs.readFileSync(new URL("results.html", import.meta.url), "utf8");
const tags = [...page.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)];
assert.equal(tags.length, 2);
const records = JSON.parse(tags[0][1]);
const nodes = {};
class Element {
  constructor() {
    this.children = [];
    this.attributes = {};
  }
  setAttribute(name, val) { this.attributes[name] = val; }
  appendChild(element) { this.children.push(element); }
  get active() { return this.attributes["aria-pressed"] === "true"; }
}
for (const [, id] of page.matchAll(/\bid="([^"]+)"/g)) nodes[id] = new Element();
nodes.records.textContent = tags[0][1];
const buttons = [...page.matchAll(/data-clock="(\w+)"/g)].map(([, clock]) =>
  Object.assign(new Element(), {dataset: {clock}}));
assert.deepEqual(buttons.map(b => b.dataset.clock), ["elapsed_ns", "catalog_ns", "callbacks_ns"]);
const document = {
  getElementById: id => nodes[id],
  createElement: () => new Element(),
  querySelectorAll: selector => {
    assert.equal(selector, "[data-clock]");
    return buttons;
  }
};
vm.runInNewContext(tags[1][1], {document});
const rows = nodes.plot.children;
const tiers = ["medium", "large", "super"];
assert.equal(rows.length, 3);
assert(buttons[0].active && rows[2].active);
const descriptions = new Set();
for (const button of buttons) {
  button.onclick();
  descriptions.add(nodes.definition.textContent);
  assert.deepEqual(buttons.filter(b => b.active), [button]);
  rows.forEach((row, i) => {
    row.onclick();
    assert.deepEqual(rows.filter(r => r.active), [row]);
    const tier = records[tiers[i]];
    const item = tier.clocks[button.dataset.clock];
    const [lo, mid, hi] = item.speed;
    assert(1 <= lo && lo <= mid && mid <= hi && hi <= 10000);
    assert(!/NaN|undefined|Infinity/.test(row.innerHTML));
    assert(row.attributes["aria-label"].includes(item.decision));
    assert(nodes.title.textContent.includes(tier.counts.selected.toLocaleString("en-US")));
    assert(nodes.count.textContent.includes(tier.counts.masked.toLocaleString("en-US")));
    assert(nodes.speed.textContent.startsWith(mid.toFixed(2)+"×"));
    assert(nodes.interval.textContent.startsWith(item.control[1].toFixed(3)));
    assert.equal(nodes.decision.textContent === "Inconclusive",
        item.control[0] < 0.95 || item.control[2] > 1.05);
    [nodes.stock, nodes.control, nodes.rust].forEach((node, index) => {
      const s = item.seconds[index];
      assert.equal(node.textContent, s < 1 ? (1000*s).toFixed(1)+" ms" : s.toFixed(2)+" s");
    });
  });
}
assert.equal(descriptions.size, 3);
console.log("ZTF chart checked across all nine size and clock combinations.");
