import assert from 'node:assert/strict';
import { minimatch } from 'minimatch';
import { loadConfig } from '../dist/config.js';
import { PathGuard } from '../dist/guard.js';

const guard = new PathGuard(loadConfig(['--root', process.cwd()]));
const blocked = [
  '.git', 'pkg/.git/config', 'node_modules/pkg/index.js', '.env',
  'config/.env.production', 'config/.env.example', 'a/identity.pem',
  'a/private.key', 'a/.ssh/config', 'nested/dist/index.js', 'build/output.txt',
  'nested/.cache/result', 'a/.next/data', 'coverage/result.json',
];
const ordinary = [
  'src/app.py', 'README.md', 'docs/build-guide.md', 'src/environment.ts',
  'config/example.env.txt', 'src/submodule/agent.py', 'scripts/test.mjs',
];
for (const value of blocked) assert.equal(guard.isBlockedRelativePath(value), true, value);
for (const value of ordinary) assert.equal(guard.isBlockedRelativePath(value), false, value);
const patterns = [
  ['src/app.py', 'src/**/*.py', true],
  ['src/sub/app.py', 'src/**/*.py', true],
  ['src/app.ts', 'src/**/*.py', false],
  ['src/.hidden.py', 'src/**/*.py', true],
  ['docs/a.md', '{src,docs}/**/*.{md,py}', true],
  ['src/a.ts', '{src,docs}/**/*.{md,py}', false],
  ['a/file.test.ts', '**/*.@(test|spec).ts', true],
  ['a/file.ts', '**/*.@(test|spec).ts', false],
];
for (const [name, glob, expected] of patterns) assert.equal(minimatch(name, glob, { dot: true }), expected, name + ' / ' + glob);
console.log('path matcher contract: ' + (blocked.length + ordinary.length + patterns.length) + ' cases passed');
