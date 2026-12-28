import test from "node:test";
import assert from "node:assert/strict";
import { blocks, links } from "../src/components/motion/plot.ts";
import { chapters, chapterSeconds, sequencePosition, sequenceRate } from "../src/components/motion/chapters.ts";

test("all six previews stay inside their replay chapter with a still for reduced motion", () => {
  assert.deepEqual(chapters.map(({id}) => id), ["placement", "routing", "pours", "checks", "rf", "thermal"]);
  assert.equal(chapters.length * chapterSeconds, 72);
  chapters.forEach(({id,start,end,still}, index) => {
    assert.ok(start >= index * chapterSeconds && end < (index+1) * chapterSeconds, id);
    assert.ok(start < still && still < end, id);
  });
});

test("homepage playback advances every eight seconds and loops without losing elapsed time", () => {
  for (let index = 0; index < 6; index++) {
    assert.equal(sequencePosition(index * 8 * sequenceRate).index, index);
    assert.equal(sequencePosition(((index+1) * 8 - .01) * sequenceRate).index, index);
  }
  assert.deepEqual(sequencePosition(48 * sequenceRate), { time: 0, index: 0 });
  assert.deepEqual(sequencePosition(96.5 * sequenceRate), { time: .75, index: 0 });
});

test("the assembly shows the 54 fitted parts, excluding unpopulated footprints", () => {
  const bodies = Object.values(blocks).flat();
  const refs = new Set(bodies.map(([name]) => name));
  assert.equal(bodies.length, 54);
  assert.equal(refs.size, bodies.length);
  for (const ref of ["C13", "J2", "R11"]) assert.ok(!refs.has(ref));
  assert.deepEqual(blocks.fixed.map(([ref]) => ref).sort(), ["ANT1", "U4", "U5"]);
});

test("every illustrated airwire can follow both of its blocks", () => {
  assert.ok(links.length > 0);
  for (const [a,x,y,b,u,v] of links) {
    assert.ok(Object.hasOwn(blocks,a) && Object.hasOwn(blocks,b));
    assert.ok([x,y,u,v].every(Number.isFinite));
    assert.ok(Math.hypot(x-u,y-v) > 0);
  }
});
