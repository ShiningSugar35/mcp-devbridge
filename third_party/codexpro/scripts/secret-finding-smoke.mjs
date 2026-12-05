import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { firstSecretFinding, hasSecretValue, redactSensitiveText } from '../dist/redact.js';
import { loadConfig } from '../dist/config.js';
import { PathGuard, WorkspaceManager } from '../dist/guard.js';
import { writeTextFile, editTextFile } from '../dist/fsOps.js';

// Generated fixtures are never live credentials and never appear in test output.
const sample = randomBytes(24).toString('hex');
const data = JSON.stringify({ api_key: sample });
const finding = firstSecretFinding('heading\r\n' + data);
assert.deepEqual(finding, { rule: 'generic-field', line: 2 });
assert.equal(hasSecretValue(data), true);
assert.equal(JSON.stringify(finding).includes(sample), false);
assert.equal(redactSensitiveText(data).includes(sample), false);
assert.equal(firstSecretFinding('ordinary project notes'), undefined);
assert.equal(hasSecretValue('ordinary project notes'), false);
assert.equal(firstSecretFinding(''), undefined);
const named = 'sk-' + randomBytes(24).toString('hex');
assert.equal(firstSecretFinding(named)?.rule, 'provider-openai');
assert.equal(hasSecretValue(named), true);
assert.equal(redactSensitiveText(named).includes(named), false);

const parent = fileURLToPath(new URL('../', import.meta.url));
const tmp = await fs.mkdtemp(path.join(parent, '.secret-smoke-'));
try {
  const config = loadConfig(['--root', tmp, '--write', 'workspace']);
  const guard = new PathGuard(config);
  const workspace = new WorkspaceManager(config).defaultWorkspace();
  const verifyError = (error, operation) => {
    const message = String(error?.message ?? error);
    assert(message.includes('blocked from ' + operation));
    assert(message.includes('Rule: generic-field'));
    assert(message.includes('line: 2'));
    assert(!message.includes(sample));
    return true;
  };
  const fixture = 'heading\n' + data;
  await assert.rejects(
    writeTextFile(config, guard, workspace, 'new.txt', fixture),
    error => verifyError(error, 'write')
  );
  await assert.rejects(fs.stat(path.join(tmp, 'new.txt')), { code: 'ENOENT' });
  await fs.writeFile(path.join(tmp, 'existing.txt'), fixture, 'utf8');
  await assert.rejects(
    editTextFile(config, guard, workspace, 'existing.txt', 'heading', 'updated'),
    error => verifyError(error, 'edit')
  );
  assert(await fs.readFile(path.join(tmp, 'existing.txt'), 'utf8') === fixture);
  await writeTextFile(config, guard, workspace, 'normal.txt', 'ordinary text');
  await editTextFile(config, guard, workspace, 'normal.txt', 'ordinary', 'updated');
  assert.equal(await fs.readFile(path.join(tmp, 'normal.txt'), 'utf8'), 'updated text');
} finally {
  await fs.rm(tmp, { recursive: true, force: true });
}
console.log('secret finding metadata, mutation rejection and normal editing smoke: ok');
