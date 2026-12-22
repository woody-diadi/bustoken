import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

/** Exercise the SPA's Blob interceptor and export status screen without reaching a mail server. */
export async function checkExportDelivery({ contextFor, origin, results, pageErrors }) {
  const job = 'a1234567891011121314151617181920'
  const csv = 'request_id,quota_eq\r\nqa-1,2\r\n'
  const day = { start_at: '2026-12-21T16:00:00Z', end_at: '2026-12-22T16:00:00Z' }
  for (const language of ['zh-CN', 'en']) {
    const locale = name => new URL('../src/locales/' + language + '/' + name + '.json', import.meta.url)
    const labels = JSON.parse(await readFile(locale('runtime'), 'utf8')).usageExplorer
    const delivery = JSON.parse(await readFile(locale('common'), 'utf8')).common.delivery
    const context = await contextFor('enterprise_owner', language)
    try {
      const page = await context.newPage()
      page.setDefaultTimeout(7500)
      page.on('pageerror', error => pageErrors.push(error.message))
      const downloads = [], requests = [], statuses = ['generating', 'accepted']
      page.on('download', download => downloads.push(download))
      await page.route('**/api/**/business-time*', route => route.fulfill({
        json: { code: 200, data: { timezone: 'Asia/Shanghai', periods: { today: day } } }
      }))
      await page.route('**/api/**/usage/export*', route => {
        const url = new URL(route.request().url())
        requests.push(Object.fromEntries(url.searchParams))
        if (requests.length === 1) return route.fulfill({ contentType: 'text/csv', body: csv })
        return route.fulfill({ status: 202, json: { code: 202, data: { delivery: 'email', job_id: job } } })
      })
      await page.route('**/api/**/export-jobs/' + job, route => route.fulfill({
        json: { code: 200, data: { job_id: job, status: statuses.shift() } }
      }))
      await page.goto(origin + '/usage')
      const button = page.getByRole('button', { name: labels.export, exact: true })
      const [download] = await Promise.all([page.waitForEvent('download'), button.click()])
      assert.match(download.suggestedFilename(), /^usage-\d{4}-\d{2}-\d{2}\.csv$/)
      assert.equal(await readFile(await download.path(), 'utf8'), csv)
      await button.click()
      const alert = page.locator('.el-alert').filter({ hasText: job })
      for (const state of ['queued', 'generating', 'accepted']) {
        if (state !== 'queued') await alert.getByRole('button', { name: delivery.refresh }).click()
        await alert.getByText(delivery[state], { exact: true }).waitFor({ state: 'visible' })
      }
      assert.equal(await alert.getByRole('button', { name: delivery.refresh }).count(), 0)
      assert.equal(statuses.length, 0)
      assert.equal(downloads.length, 1)
      assert.equal(requests.length, 2)
      assert.deepEqual(requests[0], requests[1])
      assert.equal(requests[0].format, 'csv')
      assert.ok(!('page' in requests[0]) && !('per_page' in requests[0]))
      results.push({ role: 'enterprise_owner', language, kind: 'csv-and-zip-delivery', passed: true })
    } finally {
      await context.close()
    }
  }
}
