import { locateSecretFindings } from '../dist/redact.js';
import { parseValidPython, classifyPythonFinding } from '../dist/sourceSecretPolicy.js';

// Review metadata only; never return matched content.
export function reviewPythonFindings(source) {
  const tree = parseValidPython(source);
  const findings = [];
  let truncated = false;
  for (const finding of locateSecretFindings(source)) {
    if (findings.length >= 100) { truncated = true; break; }
    const classification = tree ? classifyPythonFinding(tree, source, finding) : 'requires_review';
    findings.push({ rule: finding.rule, line: finding.line, classification });
  }
  return { syntaxValid: Boolean(tree), findings, truncated };
}
