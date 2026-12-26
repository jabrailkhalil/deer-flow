// node check.mjs path/to/audit.mjs experiment.json controls.json [--baseline]
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { pathToFileURL } from "node:url";

const [audit, experiment, controls, ...flags] = process.argv.slice(2);
const baseline = flags.length !== 0;
assert.deepEqual(flags, baseline ? ["--baseline"] : []);
const { inspect } = await import(pathToFileURL(audit).href);
const read = file => JSON.parse(readFileSync(file, "utf8").replace(/^\uFEFF/, ""));
const study = read(experiment);
const { cases } = read(controls);
const totals = { baseline, rawChanged: 0, classified: 0, classRows: 0 };

function notebook(text) {
  const kernelspec = { name: "python3", display_name: "Python 3", language: "python" };
  const cell = { cell_type: "code", id: "report", metadata: {}, execution_count: 1,
    source: "print(report)", outputs: [{ output_type: "stream", name: "stdout", text }] };
  return new TextEncoder().encode(JSON.stringify({
    nbformat: 4, nbformat_minor: 5, metadata: { kernelspec }, cells: [cell]
  })).buffer;
}

function expected(a, b) {
  assert.deepEqual(a.labels, b.labels);
  assert.deepEqual(a.support, b.support);
  const rows = a.labels.map((label, i) => {
    const before = a.recall[i], after = b.recall[i];
    const kind = +after < +before ? "lower" : +after > +before ? "higher" : "same";
    return { label, support: a.support[i], before, after, kind };
  });
  return { accuracy: [a.accuracy, b.accuracy], rows };
}

async function check(id, a, b, want) {
  const result = await inspect(notebook(a.text), notebook(b.text));
  const changed = a.text !== b.text;
  assert.equal(result.state, changed ? "different" : "same", id);
  assert.equal(result.rows.length, 1, id);
  const [row] = result.rows;
  assert.equal(row.changed, changed, id);
  if (changed) {
    assert.equal(row.diff?.output, 1, id);
    assert.ok(row.diff.saved && row.diff.replay && row.diff.saved !== row.diff.replay, id);
    totals.rawChanged++;
  } else assert.equal(row.diff, null, id);
  if (baseline) return assert.equal(row.classification, undefined, id);
  assert.deepEqual(row.classification, want, id);
  totals.classified++;
  totals.classRows += row.classification.rows.length;
}

// Independently recompute the displayed values before using any study run.
const sum = values => values.reduce((x, y) => x + y, 0);
const score = (hits, n) => (hits / n).toFixed(2);
function validate(run, seed, size) {
  assert.equal(run.seed, seed);
  assert.equal(run.labels.length, size);
  assert.equal(new Set(run.labels).size, size);
  assert.equal(run.support.length, size);
  assert.equal(run.hits.length, size);
  for (const [i, hits] of run.hits.entries()) {
    const n = run.support[i];
    assert.ok(Number.isInteger(n) && n > 0 && Number.isInteger(hits) && hits >= 0 && hits <= n);
  }
  assert.equal(run.correct, sum(run.hits));
  assert.equal(run.total, sum(run.support));
  assert.equal(run.accuracy, score(run.correct, run.total));
  assert.deepEqual(run.recall, run.hits.map((hits, i) => score(hits, run.support[i])));
}

const counts = () => ({ pairs: 0, same_printed: 0, same_exact: 0, rounding_only: 0,
  same_printed_recall_moves: 0, same_exact_recall_moves: 0 });
const reference = counts();
assert.deepEqual(Object.keys(study).sort(), ["digits", "iris", "wine"]);
for (const [name, { runs, counts: saved }] of Object.entries(study)) {
  assert.equal(runs.length, 32, name);
  runs.forEach((run, i) => validate(run, i, name === "digits" ? 10 : 3));
  const stats = counts();
  for (const [i, a] of runs.entries()) for (const b of runs.slice(i + 1)) {
    const want = expected(a, b);
    await check(`${name}/${a.seed}/${b.seed}`, a, b, want);
    stats.pairs++;
    if (a.accuracy !== b.accuracy) continue;
    const moved = want.rows.some(row => row.kind !== "same");
    stats.same_printed++;
    stats.same_printed_recall_moves += Number(moved);
    if (a.correct !== b.correct) stats.rounding_only++;
    else {
      stats.same_exact++;
      stats.same_exact_recall_moves += Number(moved);
    }
  }
  assert.deepEqual(stats, saved, name);
  for (const key of Object.keys(stats)) reference[key] += stats[key];
}
assert.deepEqual(reference, { pairs: 1488, same_printed: 432, same_exact: 311,
  rounding_only: 121, same_printed_recall_moves: 212, same_exact_recall_moves: 91 });

// The generator supplies the direction oracle. Read the other fields by
// fixed position in its controlled layout, preserving spaces inside labels.
function control(text) {
  const lines = text.trimEnd().split("\n");
  const fields = lines.slice(2, -4).map(line => line.trim().split(/\s+/));
  return { text, accuracy: lines.at(-3).trim().split(/\s+/)[1],
    labels: fields.map(f => f.slice(0, -4).join(" ")),
    support: fields.map(f => Number(f.at(-1))), recall: fields.map(f => f.at(-3)) };
}
assert.equal(cases.length, 56);
assert.equal(new Set(cases.map(c => c.id)).size, cases.length);
for (const { id, first, second, expected: oracle } of cases) {
  const a = control(first), b = control(second), want = expected(a, b);
  const labels = kind => want.rows.filter(r => r.kind === kind).map(r => r.label);
  assert.deepEqual({ accuracySame: a.accuracy === b.accuracy,
    lower: labels("lower"), higher: labels("higher") }, oracle, id);
  await check(id, a, b, want);
}
assert.ok(totals.rawChanged > 0);
assert.equal(totals.classified, baseline ? 0 : 1544);
assert.equal(totals.classRows, baseline ? 0 : 8116);
console.log(JSON.stringify({ ...totals, reference, controls: cases.length }));
