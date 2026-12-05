import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import { realpathSync } from 'node:fs';
import cp from 'node:child_process';
import { syncBuiltinESMExports } from 'node:module';
import { setTimeout as delay } from 'node:timers/promises';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const built = (name) => import(pathToFileURL(path.join(root, 'dist', name)).href);
const [{ loadConfig }, { PathGuard, WorkspaceManager }, { searchWorkspace }, analysisApi] = await Promise.all([
  built('config.js'), built('guard.js'), built('searchOps.js'), built('analysis/index.js'),
]);
const createdRoot = await fs.mkdtemp(path.join(os.tmpdir(), 'codexpro-search-deadline-'));
let tmp = createdRoot;
// Reproduce Windows runners that supply a different spelling of the same
// temp directory than WorkspaceManager's canonical realpath.
if (process.platform === 'win32') {
  const alias = path.join(path.dirname(createdRoot), path.basename(createdRoot).toUpperCase());
  try {
    if (realpathSync.native(alias) === realpathSync.native(createdRoot)) tmp = alias;
  } catch { /* Case-sensitive Windows directories keep the original spelling. */ }
}
const originalStat = fs.stat;
const originalRead = fs.readFile;
const originalSpawn = cp.spawn;
let rgMode = false;
let commandDelayMs = 0;
let rgPid;
let rgArgs;
let rgClosed;
cp.spawn = (name, args, options) => {
  if (name === 'where' || name === '/bin/sh') {
    return originalSpawn(process.execPath, ['-e', `setTimeout(()=>process.exit(${rgMode ? 0 : 1}), ${commandDelayMs})`], options);
  }
  if (name === 'rg') {
    rgArgs = args;
    // Match real rg: output paths are based on the actual scan target.
    const fakeMatch = JSON.stringify({ type: 'match', data: {
      path: { text: path.join(args.at(-1), 'a-first.txt') },
      line_number: 1, lines: { text: 'needle\n' },
    } });
    const child = originalSpawn(process.execPath, ['-e', `console.log(${JSON.stringify(fakeMatch)}); setInterval(()=>{},1000)`], options);
    rgPid = child.pid;
    rgClosed = new Promise((resolve) => child.once('close', resolve));
    return child;
  }
  return originalSpawn(name, args, options);
};
syncBuiltinESMExports();

try {
  await fs.writeFile(path.join(tmp, 'a-first.txt'), 'needle first\n');
  await fs.writeFile(path.join(tmp, 'z-slow.txt'), 'needle last\n');
  const config = loadConfig(['--root', tmp, '--bash', 'off', '--write', 'off']);
  config.analysisEnabled = false;
  const guard = new PathGuard(config);
  const workspace = new WorkspaceManager(config).defaultWorkspace();
  const rootTarget = guard.resolve(workspace, '.').absPath;
  const isRootStat = (value) => path.relative(rootTarget, String(value)) === '';

  // Default search policy is 30s. This observes the real timer without waiting for it.
  {
    const originalSetTimeout = globalThis.setTimeout;
    const delays = [];
    globalThis.setTimeout = function(callback, ms, ...args) {
      delays.push(ms);
      return originalSetTimeout(callback, ms, ...args);
    };
    try {
      await searchWorkspace(config, guard, workspace, { query: 'needle', root: 'a-first.txt' });
    } finally {
      globalThis.setTimeout = originalSetTimeout;
    }
    assert(delays.includes(30_000), `default search deadline must be 30000ms, observed ${delays.join(',')}`);
  }

  // Structured search starts after command discovery: its build/wait budget must use
  // the OUTER deadline's remaining time, capped below 25s, not restart a full window.
  {
    analysisApi.invalidateWorkspaceAnalysis(workspace.id);
    commandDelayMs = 100;
    const originalSetTimeout = globalThis.setTimeout;
    const delays = [];
    globalThis.setTimeout = function(callback, ms, ...args) {
      delays.push(ms);
      return originalSetTimeout(callback, ms, ...args);
    };
    try {
      await searchWorkspace({ ...config, analysisEnabled: true }, guard, workspace, {
        query: 'needle', root: 'a-first.txt', intent: 'text', timeoutMs: 1_000
      });
    } finally {
      globalThis.setTimeout = originalSetTimeout;
      commandDelayMs = 0;
    }
    assert(delays.includes(1_000), `outer test deadline missing: ${delays.join(',')}`);
    const remainingBudgets = delays.filter((ms) => ms >= 300 && ms < 1_000);
    assert(remainingBudgets.length >= 2, `structured build/wait must share remaining budget, observed ${delays.join(',')}`);
    assert(!delays.includes(15_000), `search-triggered analysis must not restart the legacy15s build timer: ${delays.join(',')}`);
  }
  fs.stat = async (...args) => {
    if (isRootStat(args[0])) await delay(650);
    return originalStat(...args);
  };
  const started = performance.now();
  const timed = await searchWorkspace(config, guard, workspace, { query: 'needle', timeoutMs: 100 });
  const elapsed = performance.now() - started;
  assert(elapsed < 500, `search ignored shared deadline: ${elapsed}ms`);
  assert(timed.truncated && timed.warnings?.some((w) => /deadline|budget/i.test(w)));
  assert(!timed.text.includes('No matches.'));
  fs.stat = originalStat;
  await delay(800); // Underlying uncancellable stat must finish before more probes.
  if (!process.argv.includes('--deadline-only')) {
    let unblock;
    const barrier = new Promise((resolve) => { unblock = resolve; });
    fs.readFile = async (...args) => {
      if (String(args[0]).endsWith('z-slow.txt')) await barrier;
      return originalRead(...args);
    };
    const partial = await searchWorkspace(config, guard, workspace, { query: 'needle', timeoutMs: 800 });
    assert(partial.truncated && partial.matches.some((m) => m.path === 'a-first.txt'));
    assert(!partial.matches.some((m) => m.path === 'z-slow.txt'));
    unblock();
    fs.readFile = originalRead;
    await delay(100);
    const complete = await searchWorkspace(config, guard, workspace, { query: 'needle' });
    assert.equal(complete.matches.length, 2);
    assert.equal(complete.truncated, false);
    const limited = await searchWorkspace(config, guard, workspace, { query: 'needle', maxResults: 1 });
    assert.equal(limited.matches.length, 1);
    assert.equal(limited.truncated, true);
    const scoped = await searchWorkspace(config, guard, workspace, { query: 'needle', root: 'a-first.txt' });
    assert.deepEqual(scoped.matches.map((m) => m.path), ['a-first.txt']);

    let release;
    const held = new Promise((resolve) => { release = resolve; });
    fs.stat = async (...args) => {
      if (isRootStat(args[0])) await held;
      return originalStat(...args);
    };
    const pending = Array.from({ length: 8 }, () => searchWorkspace(config, guard, workspace, { query: 'needle', timeoutMs: 400 }));
    await delay(200);
    await assert.rejects(searchWorkspace(config, guard, workspace, { query: 'needle' }), /busy|capacity/i);
    const values = await Promise.all(pending);
    assert(values.every((v) => v.truncated));
    await assert.rejects(searchWorkspace(config, guard, workspace, { query: 'needle' }), /busy|capacity/i);
    release();
    fs.stat = originalStat;
    await delay(100);
    assert.equal((await searchWorkspace(config, guard, workspace, { query: 'needle' })).matches.length, 2);

    const cancel = new AbortController();
    cancel.abort();
    await assert.rejects(searchWorkspace(config, guard, workspace, { query: 'needle', signal: cancel.signal }), /abort|cancel/i);
    rgMode = true;
    // Allow cold-process startup on loaded runners; production deadline is unchanged.
    const rg = await searchWorkspace(config, guard, workspace, { query: 'needle', regex: true, timeoutMs: 2000 });
    assert(rg.truncated && rg.used === 'ripgrep');
    assert(rg.warnings?.some((w) => /deadline|budget/i.test(w)));
    assert.deepEqual(rg.matches.map((m) => m.path), ['a-first.txt']);
    assert(rgArgs.includes('-e') && rgArgs.includes('needle'));
    assert(rgClosed, 'the real test child must have started');
    let closeTimer;
    try {
      await Promise.race([rgClosed, new Promise((_, reject) => {
        closeTimer = setTimeout(() => reject(new Error('rg child did not close after deadline')), 2000);
      })]);
    } finally { clearTimeout(closeTimer); }
    assert.throws(() => process.kill(rgPid, 0), /ESRCH|not found/i);
  }
  console.log('Search deadline, partial results, capacity, cancellation and child cleanup smoke passed.');
} finally {
  fs.stat = originalStat;
  fs.readFile = originalRead;
  cp.spawn = originalSpawn;
  syncBuiltinESMExports();
  if (rgPid) { try { process.kill(rgPid); } catch {} }
  await fs.rm(createdRoot, { recursive: true, force: true });
}
