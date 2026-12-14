const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require(path.join(__dirname, '../frontend/node_modules/playwright'))

const out = process.env.EVIDENCE_DIR
  ? path.resolve(process.env.EVIDENCE_DIR)
  : fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'campus-repair-e2e-'))
fs.mkdirSync(out, { recursive: true })
const appUrl = process.env.APP_URL || 'http://127.0.0.1:5173/'
const apiUrl = process.env.API_URL || 'http://127.0.0.1:8000'
const text = `图书馆2F东边饮水机按键后无法出水（联调 ${Date.now()}）`

async function capture(page, name, locator) {
  await locator.screenshot({ path: path.join(out, `${name}.png`), animations: 'disabled' })
}

async function main() {
  const browser = await chromium.launch({ channel: process.env.BROWSER_CHANNEL || 'chrome', headless: true })
  try {
    const page = await browser.newPage({ viewport: { width: 1320, height: 900 } })
    const errors = []
    page.on('pageerror', (error) => errors.push(error.message))
    await page.goto(appUrl)
    await page.getByText('MySQL 已连接', { exact: true }).waitFor()
    await page.locator('#report-text').fill(text)

    const extraction = page.waitForResponse((r) => r.url().endsWith('/api/nlp/extract'))
    await page.getByRole('button', { name: '提取信息', exact: true }).click()
    const fields = (await (await extraction).json()).fields
    assert.equal(fields.location, '图书馆2F东侧')
    assert.equal(fields.priority, 'normal')
    await page.locator('#priority-select').selectOption('high')
    await capture(page, 'extract', page.locator('.extraction-panel'))

    const retrieval = page.waitForResponse((r) => r.url().endsWith('/api/nlp/search'))
    await page.getByRole('button', { name: '查找相似报修', exact: true }).click()
    const matches = (await (await retrieval).json()).items
    assert.ok(matches.length > 0)
    await page.locator('.match-row').filter({ has: page.locator('.match-score') }).first().locator('input').check()
    await capture(page, 'search', page.locator('.results-panel'))

    const generation = page.waitForResponse((r) => r.url().endsWith('/api/nlp/draft'), { timeout: 55000 })
    await page.getByRole('button', { name: '生成工单草稿', exact: true }).click()
    const response = await generation
    assert.equal(response.status(), 200, await response.text())
    const { fields: draftFields, draft, related } = await response.json()
    assert.equal(draftFields.priority, 'high')
    assert.ok(typeof draft.provider === 'string' && draft.provider.length > 0)
    assert.ok(draft.summary.includes('优先级：高'))
    assert.ok(draft.summary.includes('处理记录'))
    assert.ok(draft.summary.includes('处理结果'))
    assert.ok(related[0])
    await page.locator('#draft-title-input').waitFor()
    await capture(page, 'draft', page.locator('.draft-panel'))
    await capture(page, 'desktop', page.locator('body'))

    const edited = `${draft.title.slice(0, 95)}（流程验收 ${Date.now()}）`
    await page.locator('#draft-title-input').fill(edited)
    const write = page.waitForResponse((r) => r.url().endsWith('/api/cases'))
    await page.getByRole('button', { name: '保存草稿', exact: true }).click()
    const writeResponse = await write
    assert.equal(writeResponse.status(), 201, await writeResponse.text())
    const saved = await writeResponse.json()
    assert.equal(saved.related_report_id, related[0].id)
    assert.equal(saved.priority, 'high')
    assert.ok(saved.summary.includes(`工单编号：WO-${String(saved.id).padStart(6, '0')}`))

    await page.getByRole('button', { name: '工单列表', exact: true }).click()
    await page.getByText(edited, { exact: true }).waitFor()
    const orderRow = page.locator('tbody tr').filter({ hasText: edited })
    assert.equal(await orderRow.locator('.priority-high').filter({ hasText: '高' }).count(), 1)
    await orderRow.getByRole('button', { name: '提交受理', exact: true }).click()
    await page.getByText('已更新为“待受理”').waitFor()
    await orderRow.getByRole('button', { name: '开始处理', exact: true }).click()
    await page.getByText('已更新为“处理中”').waitFor()
    await orderRow.getByRole('button', { name: '标记完成', exact: true }).click()
    await page.getByText('已更新为“已完成”').waitFor()
    await page.locator('#order-status-filter').selectOption('completed')
    await page.getByRole('button', { name: '应用筛选' }).click()
    const rows = await page.request.get(`${apiUrl}/api/work-orders?priority=high&status=completed`)
    const filtered = await rows.json()
    assert.ok(filtered.some((order) => order.id === saved.id && order.priority === 'high'))
    await capture(page, 'orders', page.locator('.orders-panel'))

    const blank = await page.request.post(`${apiUrl}/api/nlp/extract`, { data: { text: '   ' } })
    assert.equal(blank.status(), 422)
    assert.deepEqual(errors, [])

    const mobile = await browser.newPage({ viewport: { width: 375, height: 812 }, isMobile: true })
    await mobile.goto(appUrl)
    await mobile.getByText('MySQL 已连接', { exact: true }).waitFor()
    assert.ok(await mobile.evaluate(() => document.documentElement.scrollWidth <= innerWidth))
    await capture(mobile, 'mobile', mobile.locator('body'))

    const result = {
      fields,
      final_priority: saved.priority,
      draft_provider: draft.provider,
      saved,
      completed_status: filtered.find((order) => order.id === saved.id).status,
      blank_status: blank.status(),
      mobile_width: 375,
      browser_errors: errors,
    }
    fs.writeFileSync(path.join(out, 'browser-result.json'), JSON.stringify(result, null, 2))
    console.log(JSON.stringify({ priority: saved.priority, status: result.completed_status, saved_id: saved.id, provider: draft.provider, blank_status: blank.status(), mobile_width: 375, evidence_dir: out }))
  } finally {
    await browser.close()
  }
}

main().catch((error) => { console.error(error.stack || error.message); process.exitCode = 1 })
