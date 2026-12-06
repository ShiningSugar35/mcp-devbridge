import assert from 'node:assert/strict';
import { randomBytes } from 'node:crypto';
import { spawn } from 'node:child_process';
import { realpathSync } from 'node:fs';
import fs from 'node:fs/promises';
import net from 'node:net';
import path from 'node:path';
import { setTimeout as delay } from 'node:timers/promises';
import { Client, StreamableHTTPClientTransport } from '@modelcontextprotocol/client';

const tmp = await fs.mkdtemp(path.resolve('.workspace-alias-http-'));
const base = path.join(tmp, 'base');
const alternate = path.join(tmp, 'Alternate');
let child;
let closed;
const clients = [];
try {
  await fs.mkdir(base);
  await fs.mkdir(alternate);
  await fs.writeFile(path.join(alternate, 'selected.txt'), 'alternate identity');
  const canonical = realpathSync.native(alternate);
  const alias = path.join(tmp, 'alternate-alias');
  await fs.symlink(alternate, alias, process.platform === 'win32' ? 'junction' : 'dir');
  assert.notEqual(alias, canonical);
  assert.equal(realpathSync.native(alias), canonical);
  const server = net.createServer();
  const port = await new Promise((resolve, reject) => {
    server.once('error', reject);
    server.listen(0, '127.0.0.1', () => {
      const p = server.address().port;
      server.close(() => resolve(p));
    });
  });
  const sample = randomBytes(32).toString('hex');
  child = spawn(process.execPath, ['dist/http.js'], {
    cwd: path.resolve('.'),
    env: {
      ...process.env,
      CODEXPRO_ROOT: base,
      CODEXPRO_ALLOWED_ROOTS: [base, canonical].join(path.delimiter),
      CODEXPRO_HOST: '127.0.0.1',
      CODEXPRO_PORT: String(port),
      CODEXPRO_HTTP_TOKEN: sample,
      CODEXPRO_SYSTEM_ACCESS: '0',
      CODEXPRO_BASH_MODE: 'off',
      CODEXPRO_WRITE_MODE: 'workspace',
      CODEXPRO_TOOL_MODE: 'full',
      CODEXPRO_TOOL_CARDS: '0',
      CODEXPRO_TUNNEL_MODE: '0',
    },
    stdio: ['ignore', 'ignore', 'pipe'],
    windowsHide: true,
  });
  closed = new Promise(resolve => child.once('close', resolve));
  await new Promise((resolve, reject) => {
    let output = '';
    const timer = setTimeout(() => reject(new Error('test HTTP server readiness timeout')), 15000);
    const finish = (error) => {
      clearTimeout(timer);
      child.off('close', stopped);
      child.stderr.off('data', chunk);
      error ? reject(error) : resolve();
    };
    const stopped = () => finish(new Error('test HTTP server exited before ready'));
    const chunk = data => {
      output = (output + String(data)).slice(-4096);
      if (output.includes('HTTP MCP listening')) finish();
    };
    child.once('close', stopped);
    child.stderr.on('data', chunk);
  });
  child.stderr.resume();
  const url = new URL('http://127.0.0.1:' + port + '/mcp');
  async function connect(affinity) {
    const client = new Client({name: 'workspace-alias-smoke', version: '1.0.0'});
    const transport = new StreamableHTTPClientTransport(url, {
      requestInit: {
        headers: {
          Authorization: 'Bearer ' + sample,
          'x-mcp-devbridge-client-affinity': affinity,
        },
      },
    });
    clients.push(client);
    await client.connect(transport);
    return client;
  }
  async function call(client, name, args = {}) {
    const res = await client.callTool({name, arguments: args});
    assert(!res.isError, 'test tool failed: ' + name);
    return res.structuredContent;
  }
  const first = await connect('alias-first');
  const second = await connect('alias-second');
  const opened = await call(first, 'open_workspace', {root: alias, include_tree: false});
  const canonicalOpen = await call(first, 'open_workspace', {root: canonical, include_tree: false});
  assert.equal(canonicalOpen.workspace_id, opened.workspace_id);
  const firstList = await call(first, 'list_workspaces');
  const secondList = await call(second, 'list_workspaces');
  assert.equal(firstList.selected_workspace_id, opened.workspace_id);
  assert.notEqual(secondList.selected_workspace_id, opened.workspace_id);
  for (const listed of [firstList, secondList]) {
    const matching = listed.workspaces.filter(ws => ws.id === opened.workspace_id);
    assert.equal(matching.length, 1);
    assert.equal(path.relative(canonical, matching[0].root), '');
  }
  const selected = await first.callTool({name: 'read', arguments: {path: 'selected.txt'}});
  assert(!selected.isError);
  assert(selected.content.some(part => part.type === 'text' && part.text.includes('alternate identity')));
  const privatePath = await first.callTool({name: 'read', arguments: {path: '.env'}});
  assert(privatePath.isError);
  assert.equal(privatePath.structuredContent.error_code, 'protected_path');
  const pretend = randomBytes(24).toString('hex');
  const prohibited = 'api_key = ' + JSON.stringify(pretend);
  const rejected = await first.callTool({name: 'write', arguments: {
    path: 'test-value.txt', content: prohibited,
  }});
  assert(rejected.isError);
  assert.equal(rejected.structuredContent.error_code, 'content_review_required');
  assert(!JSON.stringify(rejected).includes(pretend));
  await assert.rejects(fs.stat(path.join(alternate, 'test-value.txt')), {code: 'ENOENT'});
  const ordinary = await call(first, 'write', {path: 'ordinary.txt', content: 'before'});
  assert.equal(ordinary.path, 'ordinary.txt');
  const rejectedEdit = await first.callTool({name: 'edit', arguments: {
    path: 'ordinary.txt', old_text: 'before', new_text: prohibited,
  }});
  assert(rejectedEdit.isError);
  assert.equal(rejectedEdit.structuredContent.error_code, 'content_review_required');
  assert(!JSON.stringify(rejectedEdit).includes(pretend));
  assert.equal(await fs.readFile(path.join(alternate, 'ordinary.txt'), 'utf8'), 'before');
  const patch = [
    'diff --git a/ordinary.txt b/ordinary.txt',
    '--- a/ordinary.txt', '+++ b/ordinary.txt', '@@ -1 +1 @@',
    '-before', '+' + prohibited, '',
  ].join('\n');
  const rejectedPatch = await first.callTool({name: 'apply_patch', arguments: {patch}});
  assert(rejectedPatch.isError);
  assert.equal(rejectedPatch.structuredContent.error_code, 'content_review_required');
  assert(!JSON.stringify(rejectedPatch).includes(pretend));
  assert.equal(await fs.readFile(path.join(alternate, 'ordinary.txt'), 'utf8'), 'before');
  console.log('HTTP workspace alias identity, client isolation and typed denial smoke: ok');
} finally {
  for (const client of clients.reverse()) {
    try { await client.close(); } catch { /* cleanup */ }
  }
  if (child) {
    child.kill();
    await Promise.race([closed, delay(3000)]);
  }
  await fs.rm(tmp, {recursive: true, force: true});
}
