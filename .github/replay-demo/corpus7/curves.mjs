// Read the named Keras logs in saved stdout. Never evaluate notebook source.
const MAX_MODELS = 32, MAX_EPOCHS = 512;
const header = /^\*\*\* Building model for ([A-Za-z0-9_][A-Za-z0-9_.-]{0,63}) \*\*\*$/;
const epochLine = /^Epoch ([1-9]\d{0,2})\/([1-9]\d{0,2})$/;
const decimal = /^(?:0\.\d{1,24}|1\.0{1,24})$/;

function stdout(cell) {
  if (cell?.cell_type !== "code" || !Array.isArray(cell.outputs) || cell.outputs.length !== 1) return;
  const [out] = cell.outputs;
  if (out?.output_type !== "stream" || out.name !== "stdout") return;
  const parts = typeof out.text === "string" ? [out.text] : out.text;
  if (!Array.isArray(parts) || parts.length > 4096) return;
  let text = "";
  for (const part of parts) {
    if (typeof part !== "string" || text.length + part.length > 131072) return;
    text += part;
  }
  text = text.replace(/\r\n/g, "\n");
  if (/[^\x20-\x7e\n]/.test(text)) return;
  const lines = text.split("\n", 4097);
  if (lines.length <= 4096 && lines.every(line => line.length <= 1024)) return lines;
}

function validationAccuracy(line) {
  // A standalone score or a complete Keras summary, never a partial progress row.
  const fields = line.split(" - ");
  const value = /^val_accuracy: (\S+)$/.exec(fields.pop())?.[1];
  if (!value || !decimal.test(value)) return;
  if (!fields.length) return value;
  const steps = /^([1-9]\d{0,8})\/([1-9]\d{0,8})$/.exec(fields[0]);
  if (!steps || steps[1] !== steps[2] || fields.length !== 5 ||
      !/^\d{1,6}s$/.test(fields[1]) || !/^loss: \d+\.\d+$/.test(fields[2]) ||
      !fields[3].startsWith("accuracy: ") || !decimal.test(fields[3].slice(10)) ||
      !/^val_loss: \d+\.\d+$/.test(fields[4])) return;
  return value;
}

function pointsFor(lines) {
  let total, pending;
  const points = [];
  for (const line of lines) {
    if (!line) continue;
    if (!total && /^Train for \d+ steps, validate for \d+ steps$/.test(line)) continue;
    // TensorFlow can print its library loader message after the epoch header.
    if (/^\d{4}-\d\d-\d\d [\d:.]+: I tensorflow\/[\w/_.]+:\d+\] Successfully opened dynamic library [\w.-]+$/.test(line)) continue;
    if (points.length === total && /^(?:\.+|-+|Ran \d+ tests in \d+\.\d+s|OK)$/.test(line)) continue;
    const epoch = epochLine.exec(line);
    if (epoch) {
      total ??= Number(epoch[2]);
      if (pending || total > MAX_EPOCHS || total !== Number(epoch[2]) ||
          Number(epoch[1]) !== points.length + 1 || points.length >= total) return;
      pending = Number(epoch[1]);
      continue;
    }
    const accuracy = validationAccuracy(line);
    if (!pending || accuracy === undefined) return;
    points.push({ epoch: pending, accuracy });
    pending = undefined;
  }
  if (!pending && points.length === total && total >= 2) return points;
}

export function curves(cell) {
  const lines = stdout(cell);
  if (!lines) return;
  const blocks = new Map();
  let current, count = 0;
  for (const line of lines) {
    const match = header.exec(line);
    if (match) {
      if (++count > MAX_MODELS) return;
      current = [];
      // Exclude every occurrence of a repeated name, including the first one.
      blocks.set(match[1], blocks.has(match[1]) ? undefined : current);
    } else if (/\*{3}|building model for/i.test(line)) {
      return;
    } else if (current) {
      current.push(line);
    } else if (/epoch|accuracy|val_acc/i.test(line)) {
      return;
    }
  }
  const series = [], skipped = [];
  for (const [name, block] of blocks) {
    const points = block && pointsFor(block);
    if (points) series.push({ name, points });
    else skipped.push(name);
  }
  if (series.length >= 2) return skipped.length ? { series, skipped } : { series };
}

export function compareCurves(parsed, nameA, nameB) {
  if (nameA === nameB || !Array.isArray(parsed?.series) || parsed.series.length > MAX_MODELS) return;
  const { series, skipped = [] } = parsed;
  if (!Array.isArray(skipped) || skipped.length > MAX_MODELS ||
      skipped.includes(nameA) || skipped.includes(nameB)) return;
  const index = new Map();
  for (const item of series) {
    if (typeof item?.name !== "string" || !/^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$/.test(item.name) ||
        index.has(item.name) || !Array.isArray(item.points)) return;
    index.set(item.name, item.points);
  }
  const a = index.get(nameA), b = index.get(nameB);
  if (!a || !b || a.length !== b.length || a.length < 2 || a.length > MAX_EPOCHS) return;
  const rows = [];
  let last, switches = 0;
  for (let i = 0; i < a.length; i++) {
    if (a[i]?.epoch !== i + 1 || b[i]?.epoch !== i + 1) return;
    const before = a[i].accuracy, after = b[i].accuracy;
    if (typeof before !== "string" || typeof after !== "string" ||
        !decimal.test(before) || !decimal.test(after)) return;
    // Same-width strings compare exactly, even beyond IEEE-754 precision.
    const width = Math.max(before.length, after.length);
    const x = before.padEnd(width, "0"), y = after.padEnd(width, "0");
    const leader = x === y ? "tie" : x > y ? "first" : "second";
    rows.push({ epoch: i + 1, before, after, leader });
    if (leader !== "tie") {
      if (last && last !== leader) switches++;
      last = leader;
    }
  }
  return { rows, switches };
}
