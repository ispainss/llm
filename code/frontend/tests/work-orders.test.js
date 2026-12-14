import assert from 'node:assert/strict'
import test from 'node:test'

import { allowedNextStatuses, nextStatusLabels, priorityLabels, workOrderStatusLabels } from '../src/work-orders.js'

test('all four user-facing priorities are labeled', () => {
  assert.deepEqual(Object.values(priorityLabels), ['低', '普通', '高', '紧急'])
})

test('status actions expose only legal workflow transitions', () => {
  assert.deepEqual(allowedNextStatuses('draft'), ['pending'])
  assert.deepEqual(allowedNextStatuses('pending'), ['in_progress', 'cancelled'])
  assert.deepEqual(allowedNextStatuses('in_progress'), ['completed'])
  assert.deepEqual(allowedNextStatuses('completed'), [])
  assert.deepEqual(allowedNextStatuses('cancelled'), [])
  for (const next of ['pending', 'in_progress', 'completed', 'cancelled']) assert.ok(nextStatusLabels[next])
  assert.equal(workOrderStatusLabels.in_progress, '处理中')
})
