import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import fs from 'node:fs/promises';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { loadConfig } from '../dist/config.js';
import { PathGuard, WorkspaceManager } from '../dist/guard.js';
import { writeTextFile, editTextFile } from '../dist/fsOps.js';
import { hasSecretValue, redactSensitiveText } from '../dist/redact.js';

// All mutations are confined to a disposable workspace. The actual application
// source is only read as a realistic positive fixture, never altered by this test.
const root = fileURLToPath(new URL('../', import.meta.url));
const source = await fs.readFile(fileURLToPath(new URL('../../../src/local_dev_mcp_bridge/desktop_main.py', import.meta.url)), 'utf8');
const sample = randomBytes(24).toString('hex');
const literal = 'api_key' + ' = ' + JSON.stringify(sample);
const named = 'sk-' + randomBytes(24).toString('hex');
const tmp = await fs.mkdtemp(path.join(root, '.source-admission-'));
try {
  const config = loadConfig(['--root', tmp, '--write', 'workspace']);
  const guard = new PathGuard(config);
  const workspace = new WorkspaceManager(config).defaultWorkspace();
  const put = (name, content) => writeTextFile(config, guard, workspace, name, content);
  const edit = (name, before, after) => editTextFile(config, guard, workspace, name, before, after);
  const denied = async (name, content) => {
    await assert.rejects(put(name, content), /Secret-looking content is blocked/);
    await assert.rejects(fs.stat(path.join(tmp, name)), { code: 'ENOENT' });
  };

  await put('desktop.py', source);
  await edit('desktop.py', 'class NoWheelComboBox(', 'class UpdatedComboBox(');
  assert((await fs.readFile(path.join(tmp, 'desktop.py'), 'utf8')).includes('class UpdatedComboBox('));
  const withLiteral = source + '\n' + literal + '\n';
  await denied('literal.py', withLiteral);
  await denied('comment.py', withLiteral + '# pragma: allowlist secret\n');
  // A reviewed identifier is not an exemption for its variable name.
  const changedName = source.replace(
    /^(BRIDGE_TOKEN_CRED_NAME\s*=\s*)"[^"\r\n]+"/m,
    (_, prefix) => prefix + JSON.stringify(sample)
  );
  assert(changedName !== source);
  await denied('changed-identifier.py', changedName);
  const annotated = 'api_key' + ': str = ' + JSON.stringify(sample);
  await denied('annotated.py', source + '\n' + annotated + '\n');
  await denied('annotated-only.py', annotated + '\n');
  await put('ordinary-annotation.py', 'label: str = "ordinary descriptive text"\n');
  await denied('provider.py', source + '\nvalue = ' + JSON.stringify(named) + '\n');
  await denied('unknown.py', 'unreviewed_credential' + ' = ' + JSON.stringify(sample) + '\n' + literal);
  await denied('plain.txt', source);
  await denied('broken.py', source + '\ndef invalid(\n');
  assert.equal(hasSecretValue(source), true);
  assert(!redactSensitiveText(literal).includes(sample));
  const ordinary = 'x = 1\n';
  await put('ordinary.py', ordinary);
  await assert.rejects(edit('ordinary.py', ordinary, literal + '\n'), /Secret-looking content is blocked/);
  assert.equal(await fs.readFile(path.join(tmp, 'ordinary.py'), 'utf8'), ordinary);
} finally {
  await fs.rm(tmp, { recursive: true, force: true });
}
console.log('source admission, conservative fallback, and unchanged protection smoke: ok');
