import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { readFile } from 'node:fs/promises';
import { fileURLToPath } from 'node:url';
import { reviewPythonFindings } from './secret-source-review.mjs';
import { hasSecretValue, locateSecretFindings } from '../dist/redact.js';

const source = await readFile(fileURLToPath(new URL('../../../src/local_dev_mcp_bridge/desktop_main.py', import.meta.url)), 'utf8');
const report = reviewPythonFindings(source);
assert.equal(report.syntaxValid, true);
assert.equal(report.truncated, false);
assert(report.findings.some(item => item.classification === 'indirect_reference'));
assert(report.findings.some(item => item.classification === 'control_flow'));
assert(report.findings.filter(item => item.classification === 'reviewed_identifier').length >= 2);
assert(report.findings.every(item => Object.keys(item).sort().join(',') === 'classification,line,rule'));

// General text admission and output redaction remain independent of source semantics.
const sample = randomBytes(24).toString('hex');
const literal = JSON.stringify({ api_key: sample });
const literalReport = reviewPythonFindings(literal);
assert(literalReport.findings.length > 0);
assert(literalReport.findings.every(item => !['control_flow', 'indirect_reference', 'reviewed_identifier'].includes(item.classification)));
assert(!JSON.stringify(literalReport).includes(sample));
assert(hasSecretValue(literal));
assert(hasSecretValue(literal + ' # pragma: allowlist secret'));
const named = 'sk-' + randomBytes(24).toString('hex');
assert(reviewPythonFindings(JSON.stringify(named)).findings.some(item => item.classification === 'credential_pattern'));
assert(hasSecretValue(named));

// Iterating metadata does not share mutable RegExp state with another scan.
const input = literal + '\n' + literal;
const expected = Array.from(locateSecretFindings(input));
const iterator = locateSecretFindings(input);
const first = iterator.next().value;
assert(hasSecretValue(literal));
assert.deepEqual([first, ...iterator], expected);
console.log('source review and unchanged credential protection: ok');
