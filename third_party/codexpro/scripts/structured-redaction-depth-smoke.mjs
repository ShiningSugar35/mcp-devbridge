import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { redactStructured } from '../dist/redact.js';

// Synthetic data only. Never print fixture values in diagnostics.
const sample = 'sk-' + randomBytes(24).toString('hex');
let nested = { label: 'ordinary value', items: [sample, 42, false, null] };
for (let i = 0; i < 12; i++) nested = { child: nested };
const result = redactStructured(nested);
assert(!JSON.stringify(result).includes(sample), 'deep structured values must be redacted');
let leaf = result;
for (let i = 0; i < 12; i++) leaf = leaf.child;
assert.equal(leaf.label, 'ordinary value');
assert.deepEqual(leaf.items, ['[REDACTED_SECRET]', 42, false, null]);
assert.equal(nested.child === result.child, false);
let extreme = { label: sample };
for (let i = 0; i < 1000; i++) extreme = { child: extreme };
const limited = JSON.stringify(redactStructured(extreme));
assert(!limited.includes(sample));
assert(limited.includes('STRUCTURED_DEPTH_LIMIT'));
const cyclic = {};
cyclic.child = cyclic;
assert(JSON.stringify(redactStructured(cyclic)).includes('STRUCTURED_DEPTH_LIMIT'));
console.log('structured redaction: ordinary nesting preserved; extreme depth safely bounded');
