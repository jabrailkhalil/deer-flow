// Only the two modules named on the command line are imported. Notebook bytes
// are data. Give each review its own parse of the same original UTF-8 bytes.
import {readFileSync} from "node:fs";
import {resolve} from "node:path";
import {pathToFileURL} from "node:url";

const original = readFileSync(0, "utf8").replace(/^\uFEFF/, "");
const load = name => import(pathToFileURL(resolve(name)).href);
const [oldModule, newModule] = await Promise.all(process.argv.slice(2, 4).map(load));

function proof(link) {
  // Keep the extension's structural evidence (including new caption,
  // auxiliary and lesson fields). Operands must be short identifiers.
  const {actual, predicted, ...rest} = link;
  for (const [k,v] of Object.entries({actual, predicted})) {
    if (typeof v === "string" && /^[A-Za-z_][A-Za-z_0-9]{0,127}$/.test(v)) rest[k] = v;
  }
  return rest;
}

function observe(plugin) {
  const x = plugin.review(JSON.parse(original));
  const count = [x.matrices.length, x.reports.length];
  const checked = x.checked.map(({matrixCell:m, reportCell:r, link, ...scores}) => {
    const matrix = x.matrices.find(z => z.cell === m);
    const report = x.reports.find(z => z.cell === r);
    const columns = {cell:r, accuracy:report.accuracy};
    for (const k of ["support", "recall", "precision", "f1"]) {
      columns[k] = report.rows.map(row => row[k]);
    }
    const position = ({output,line}) => ({output,line});
    const origin = (link.origins || []).map(o => o.cell);
    const start = Math.min(m, r, link.producer?.cell ?? m, ...origin);
    const span = Math.max(m,r) - start;
    return {
      m,r, ...scores, link:proof(link), span, long:span>=4, distance:Math.abs(m-r),
      via:link.via, producer:link.producer ?? null, skipped:link.skipped,
      matrixRun:link.matrixRun, reportRun:link.reportRun,
      positions:{matrix:position(matrix), report:position(report)},
      // Private inputs for the independent arithmetic check. Python discards
      // these before writing the artifact. Never return source or output text.
      input:[{cell:m, matrix:matrix.matrix}, columns],
    };
  });
  const suggestions = x.suggested.map(({matrixCell:m, reportCell:r, link, ...scores}) =>
    ({m,r,...scores,...(link ? {link:proof(link)} : {})}));
  const reason = x.limited ? "limit" : checked.length ? null : !x.hasOutput ? "empty"
               : count.includes(0) ? "no-both" : "unlinked";
  return {
    operandNotes:x.operandNotes ?? [], checked, count, reason, suggestions, suggested:suggestions.length,
    manual:suggestions.map(p => [p.m, p.r, p.orderIssue || "review"]),
    missing:x.missing, limited:x.limited, hasOutput:x.hasOutput,
  };
}

const previous = observe(oldModule);
const current = observe(newModule);
process.stdout.write(JSON.stringify({previous, current}));
