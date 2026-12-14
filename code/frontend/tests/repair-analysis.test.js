import assert from 'node:assert/strict'
import test from 'node:test'
import { buildAnalysis, emptyIncident, normalizeAnalysis } from '../src/repair-analysis.js'

test('new campus buildings, room numbers and every incident survive editing', () => {
  const result = normalizeAnalysis({
    building: '融云楼', room: '302', floor: null, area: '',
    incidents: [
      { device: '电脑主机', issue: '按钮失灵，无法开机', evidence: '主机按钮失灵 开不了机' },
      { device: '后排灯泡', issue: '不亮', evidence: '后排灯泡不亮' },
      { device: '投影机', issue: '接触有问题', evidence: '投影机接触有问题' },
    ],
  })
  result.incidents[2].issue = '接触问题，待核实'
  assert.deepEqual(buildAnalysis(result), {
    building: '融云楼', floor: null, area: null, room: '302',
    incidents: [
      { device: '电脑主机', issue: '按钮失灵，无法开机', evidence: '主机按钮失灵 开不了机' },
      { device: '后排灯泡', issue: '不亮', evidence: '后排灯泡不亮' },
      { device: '投影机', issue: '接触问题，待核实', evidence: '投影机接触有问题' },
    ],
  })
})

test('accept old single-fault responses and omit completely empty entries', () => {
  const state = normalizeAnalysis({ building: '图书馆', device: '饮水机', issue: ' 无法出水 ' })
  state.incidents.push(emptyIncident())
  assert.deepEqual(buildAnalysis(state).incidents, [
    { device: '饮水机', issue: '无法出水', evidence: '' },
  ])
  assert.equal(buildAnalysis(null), undefined)
})

test('preserve original evidence for unresolved incidents', () => {
  const state = normalizeAnalysis({ incidents: [{ device: null, issue: null, evidence: '实验室东西坏了' }] })
  assert.deepEqual(buildAnalysis(state).incidents, [
    { device: null, issue: null, evidence: '实验室东西坏了' },
  ])
})
