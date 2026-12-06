// Give all smoke fixtures the same canonical, disposable temp root.
// Keep the existing full smoke suite and its assertions unchanged.
import fs from 'node:fs/promises';
import { realpathSync } from 'node:fs';
import path from 'node:path';
import { spawn, spawnSync } from 'node:child_process';

const created = await fs.mkdtemp(path.resolve('.smoke-run-'));
try {
  const root = realpathSync.native(created);
  // Reproduce an external temp directory's module scope. Extensionless
  // synthetic executables must not inherit the repository's ESM package type.
  await fs.writeFile(path.join(root, 'package.json'),
    JSON.stringify({private: true, type: 'commonjs'}), {flag: 'wx'});
  const fixture = path.join(root, 'fixture-cli');
  await fs.writeFile(fixture,
    "const assert = require('node:assert/strict'); assert.equal(typeof require, 'function');\n",
    {flag: 'wx', mode: 0o700});
  const scopeProbe = spawnSync(process.execPath, [fixture], {encoding: 'utf8', timeout: 5000});
  if (scopeProbe.error || scopeProbe.status !== 0) {
    throw new Error('Temporary CommonJS fixture scope is invalid', {cause: scopeProbe.error});
  }
  await fs.unlink(fixture);
  const env = {
    ...process.env,
    TEMP: root,
    TMP: root,
    TMPDIR: root,
    GIT_CEILING_DIRECTORIES: root,
  };
  // npm provides its own CLI entry point when invoked via npm run.
  const npmCli = process.env.npm_execpath;
  if (!npmCli) throw new Error('Run through npm run smoke:isolated');
  const child = spawn(process.execPath, [npmCli, 'run', 'smoke'], {env, stdio: 'inherit'});
  process.exitCode = await new Promise((resolve, reject) => {
    child.once('error', reject);
    child.once('close', (code) => resolve(code ?? 1));
  });
} finally {
  await fs.rm(created, {recursive: true, force: true});
}
