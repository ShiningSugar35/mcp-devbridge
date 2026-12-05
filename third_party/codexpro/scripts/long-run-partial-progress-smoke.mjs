import assert from 'node:assert/strict';
import { summarizeLongRun } from '../dist/longRunOps.js';

const timestamp = '2026-12-05T00:00:00.000Z';
const step = (id, status) => ({
  id, status, title: id, acceptanceCriteria: ['verified'],
  evidence: status === 'done' ? ['verified'] : [], notes: [], updatedAt: timestamp,
});
const state = (statuses, status = 'working', paused = false) => ({
  schemaVersion: 1, runId: 'lr_test', workspaceId: 'ws_test',
  workspaceRoot: '.', title: 'partial progress', objective: 'test partial progress',
  status, steps: statuses.map((value, index) => step('s' + (index + 1), value)),
  taskIds: [], taskResolutions: {}, checkpoints: [], reviews: [],
  createdAt: timestamp, updatedAt: timestamp, workRevision: 1,
  planRevision: 1, reviewRound: 0, overallAcceptanceCriteria: [],
  ...(paused ? { continuation: { paused: true, revision: 1, history: [] } } : {}),
});
const cases = [
  ['ordinary work', state(['pending']), [], true, false],
  ['partial blocked', state(['blocked', 'pending']), [], true, false],
  ['partial in progress', state(['blocked', 'in_progress']), [], true, false],
  ['all blocked', state(['blocked', 'done']), [], false, null],
  ['active task', state(['blocked']), [{ taskId: 'task1', status: 'running' }], true, false],
  ['cancel observation', state(['blocked']), [{ taskId: 'task1', status: 'cancelling' }], true, false],
  ['unknown task', state(['blocked']), [{ taskId: 'task1', status: 'unknown' }], false, null],
  ['rework', state(['pending'], 'rework'), [], true, false],
  ['review needed', state(['done'], 'reviewing'), [], true, false],
  ['paused', state(['pending'], 'working', true), [], false, null],
  ['terminal completed', state(['done'], 'completed'), [], false, false],
  ['terminal failed', state(['blocked'], 'failed'), [], false, false],
  ['terminal cancelled', state(['pending'], 'cancelled'), [], false, false],
];
let failures = 0;
for (const [label, input, observations, recommended, reply] of cases) {
  const summary = summarizeLongRun(input, observations);
  try {
    assert.equal(summary.autonomous_continuation.recommended, recommended);
    assert.equal(summary.autonomous_continuation.user_reply_required, reply);
  } catch {
    failures += 1;
    console.error('FAIL:', label);
  }
}
console.log(cases.length - failures + '/' + cases.length + ' passed');
assert.equal(failures, 0);
