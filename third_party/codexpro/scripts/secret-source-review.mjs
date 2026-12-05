import { parser } from '@lezer/python';
import { locateSecretFindings } from '../dist/redact.js';

function nodeEquals(a, b) {
  return Boolean(a && b && a.name === b.name && a.from === b.from && a.to === b.to);
}

function valueSpan(source, finding) {
  const separator = finding.rule === 'generic-assignment' ? '=' :
    finding.rule === 'generic-field' ? ':' : null;
  if (!separator) return null;
  const fragment = source.slice(finding.from, finding.to);
  const index = fragment.indexOf(separator);
  if (index < 0) return null;
  const tail = fragment.slice(index + 1);
  const from = finding.from + index + 1 + tail.length - tail.trimStart().length;
  return { from, to: finding.to, separatorAt: finding.from + index };
}

function isControlFlow(tree, source, span) {
  const colon = tree.resolveInner(span.separatorAt, 1);
  if (colon.name !== ':' || colon.from !== span.separatorAt ||
      colon.parent?.name !== 'Body' || colon.parent.parent?.name !== 'IfStatement') return false;
  if (!/[\r\n]/.test(source.slice(colon.to, span.from))) return false;
  for (let node = tree.resolveInner(span.from, 1); node; node = node.parent) {
    if (node.from === span.from && node.to === span.to &&
        (node.name === 'VariableName' || node.name === 'MemberExpression') &&
        node.parent?.name === 'CallExpression' && nodeEquals(node.parent.firstChild, node)) return true;
  }
  return false;
}

// Review metadata only. Neither source comments nor this classifier grant
// permission to perform a rejected operation. Never return matched content.
export function reviewPythonFindings(source) {
  const tree = parser.parse(source);
  let valid = true;
  tree.iterate({ enter(node) { if (node.type.isError) valid = false; } });
  const report = [];
  let truncated = false;
  for (const finding of locateSecretFindings(source)) {
    if (report.length >= 100) { truncated = true; break; }
    const span = valueSpan(source, finding);
    let classification = span ? 'requires_review' : 'credential_pattern';
    if (valid && span) {
      if (finding.rule === 'generic-field' && isControlFlow(tree, source, span)) {
        classification = 'control_flow';
      } else {
        let node = tree.resolveInner(span.from, 1);
        while (node) {
          if (node.from === span.from && node.to === span.to) {
            if (node.name === 'String') classification = 'literal_requires_review';
            const parent = node.parent;
            if (
              finding.rule === 'generic-assignment' &&
              (node.name === 'VariableName' || node.name === 'MemberExpression') &&
              parent?.name === 'CallExpression' &&
              nodeEquals(parent.firstChild, node)
            ) classification = 'indirect_reference';
            if (classification !== 'requires_review') break;
          }
          node = node.parent;
        }
      }
    }
    report.push({ rule: finding.rule, line: finding.line, classification });
  }
  return { syntaxValid: valid, findings: report, truncated };
}
