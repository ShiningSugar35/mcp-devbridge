import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import cp from 'node:child_process';
import { syncBuiltinESMExports } from 'node:module';
import path from 'node:path';
import { loadConfig } from '../dist/config.js';
import { PathGuard, WorkspaceManager } from '../dist/guard.js';
import { searchWorkspace } from '../dist/searchOps.js';

const root = await fs.mkdtemp(path.resolve('.search-coverage-'));
const originalSpawn = cp.spawn;
const originalRead = fs.readFile;
const originalDir = fs.readdir;
let inject = true;
try {
  await fs.mkdir(path.join(root, 'unreadable-dir'));
  await fs.writeFile(path.join(root, 'unreadable-dir', 'hidden-by-error.txt'), 'needle');
  await fs.writeFile(path.join(root, 'unreadable.txt'), 'needle');
  await fs.writeFile(path.join(root, 'visible.txt'), 'other');
  cp.spawn = (name, args, options) => {
    if (name === 'where' || name === '/bin/sh') {
      return originalSpawn(process.execPath, ['-e', 'process.exit(1)'], options);
    }
    return originalSpawn(name, args, options);
  };
  syncBuiltinESMExports();
  fs.readdir = async (target, ...args) => {
    if (inject && path.basename(String(target)) === 'unreadable-dir') {
      throw Object.assign(new Error('fixture directory unreadable'), { code: 'EACCES' });
    }
    return originalDir(target, ...args);
  };
  fs.readFile = async (target, ...args) => {
    if (inject && path.basename(String(target)) === 'unreadable.txt') {
      throw Object.assign(new Error('fixture file unreadable'), { code: 'EACCES' });
    }
    return originalRead(target, ...args);
  };
  const cfg = loadConfig(['--root', root, '--bash', 'off', '--write', 'off']);
  const guard = new PathGuard(cfg);
  const ws = new WorkspaceManager(cfg).defaultWorkspace();
  await assert.rejects(searchWorkspace(cfg, guard, ws, {query: 'needle', regex: true}),
    error => error.code === 'search_backend_unavailable');
  const failed = await searchWorkspace(cfg, guard, ws, {query: 'needle'});
  assert.equal(failed.used, 'node');
  assert.equal(failed.matches.length, 0);
  assert.equal(failed.truncated, true);
  assert(!failed.text.includes('No matches.'));
  assert(failed.warnings.some(w => /unreadable director/i.test(w)));
  assert(failed.warnings.some(w => /unreadable file/i.test(w)));

  await fs.writeFile(path.join(root, 'visible.txt'), 'needle');
  const partial = await searchWorkspace(cfg, guard, ws, {query: 'needle'});
  assert(partial.truncated);
  assert.deepEqual(partial.matches.map(m => m.path), ['visible.txt']);
  inject = false;
  const complete = await searchWorkspace(cfg, guard, ws, {query: 'needle'});
  assert.equal(complete.truncated, false);
  assert.equal(complete.matches.length, 3);
  const empty = await searchWorkspace(cfg, guard, ws, {query: 'absent'});
  assert.equal(empty.truncated, false);
  assert.equal(empty.text, 'No matches.');
  const originalLimit = cfg.maxReadBytes;
  cfg.maxReadBytes = 32;
  await fs.writeFile(path.join(root, 'large.txt'), 'large-only\n' + 'x'.repeat(200));
  const oversized = await searchWorkspace(cfg, guard, ws, {query: 'large-only'});
  assert(oversized.truncated && oversized.matches.length === 0);
  assert(oversized.warnings.some(w => /text scan byte limit/i.test(w)));
  cfg.maxReadBytes = originalLimit;
  await fs.rm(path.join(root, 'large.txt'));
  console.log('Node lexical coverage smoke: incomplete and complete searches verified');
} finally {
  cp.spawn = originalSpawn;
  fs.readFile = originalRead;
  fs.readdir = originalDir;
  syncBuiltinESMExports();
  await fs.rm(root, {recursive: true, force: true});
}
