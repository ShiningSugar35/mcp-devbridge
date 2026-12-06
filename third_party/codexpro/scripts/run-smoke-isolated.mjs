// Give all smoke fixtures the same canonical, disposable temp root.
// Keep the existing full smoke suite and its assertions unchanged.
import fs from 'node:fs/promises';
import { realpathSync } from 'node:fs';
import path from 'node:path';
import { spawn } from 'node:child_process';

const created = await fs.mkdtemp(path.resolve('.smoke-run-'));
try {
  const root = realpathSync.native(created);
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
