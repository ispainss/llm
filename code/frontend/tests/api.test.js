import assert from 'node:assert/strict'
import test from 'node:test'
import { api } from '../src/api.js'

test('only explicit local mode sends use_model false for extraction and drafts', async () => {
  const requests = []
  const originalFetch = globalThis.fetch
  globalThis.fetch = async (url, options) => {
    requests.push([new URL(url).pathname, JSON.parse(options.body)])
    return new Response('{}', { status: 200, headers: { 'Content-Type': 'application/json' } })
  }
  try {
    await api.extract('校园维修')
    await api.extract('校园维修', { use_model: false })
    await api.draft({ text: '校园维修', use_model: undefined })
    await api.draft({ text: '校园维修', use_model: false })
    assert.deepEqual(requests, [
      ['/api/nlp/extract', { text: '校园维修' }],
      ['/api/nlp/extract', { text: '校园维修', use_model: false }],
      ['/api/nlp/draft', { text: '校园维修' }],
      ['/api/nlp/draft', { text: '校园维修', use_model: false }],
    ])
  } finally {
    globalThis.fetch = originalFetch
  }
})
