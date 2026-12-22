/** Verify the actual submission, funding and confirmation controls against local API fixtures. */
import assert from 'node:assert/strict'
import { readFile } from 'node:fs/promises'

const title = 'Team build quota'
const source = 4007
const option = {
  template_code: 'internal_approval_employee_quota', biz_type: 'employee_quota',
  required_fields: ['source_quota_account_id', 'amount_quota_eq'],
  client_types: ['openai_chat'], targets: [{ source_quota_account_id: source, label: 'Engineering', access_key_id: null }]
}
const row = {
  id: 43, title, status: 'pending', version: 1, current_step: 1, applicant_name: 'Synthetic employee',
  biz_type: option.biz_type, biz_detail: { amount_quota_eq: '12.25', source_quota_account_id: source },
  created_at: '2026-02-01T00:00:00Z'
}
const reply = (route, data) => route.fulfill({ json: { code: 200, data } })
const button = (scope, name) => scope.getByRole('button', { name, exact: true })

export async function checkApprovalQuota({ contextFor, origin, results, pageErrors }) {
  for (const language of ['zh-CN', 'en']) {
    const file = new URL(`../src/locales/${language}/approvals.json`, import.meta.url)
    const labels = JSON.parse(await readFile(file, 'utf8')).approvals
    for (const role of ['employee', 'department_admin']) {
      const context = await contextFor(role, language)
      try {
        const page = await context.newPage()
        page.setDefaultTimeout(7500)
        page.on('pageerror', error => pageErrors.push(error.message))
        const changes = [], reads = []
        let funding = null, completed = false
        await page.route('**/api/**/approval/**', async route => {
          const req = route.request()
          const { pathname, searchParams } = new URL(req.url())
          const action = pathname.split('/approval/')[1]
          if (req.method() !== 'GET') {
            changes.push({ action, method: req.method(), body: req.postDataJSON() })
            if (action.endsWith('/funding')) funding = 'pending'
            if (action.endsWith('/approve')) completed = true
            return reply(route, row)
          }
          reads.push({ action, ...Object.fromEntries(searchParams) })
          if (action === 'catalog') return reply(route, { options: role === 'employee' ? [option] : [] })
          if (action === 'tasks/my') {
            const rows = role === 'employee' && changes.length ? [row] : []
            return reply(route, { data: rows, total: rows.length })
          }
          if (action !== 'tasks/pending') return route.fallback()
          const issue = {
            ...row, funding_status: funding, funding_needed: funding === 'approved' ? null : '5.25',
            version: funding === 'approved' ? 3 : funding ? 2 : 1
          }
          const last = searchParams.get('page') === '2'
          const first = Array.from({ length: 20 }, (_, i) => ({ ...row, id: 100 + i, title: title + ' ' + (i + 1) }))
          return reply(route, { data: last ? completed ? [] : [issue] : first, total: completed ? 20 : 21 })
        })
        await page.goto(origin + '/approvals')
        if (role === 'employee') {
          await button(page, labels.newRequest).click()
          const dialog = page.getByRole('dialog')
          await dialog.locator('input[maxlength="256"]').fill(title)
          await dialog.locator('.el-select').nth(1).click()
          await page.getByRole('option').filter({ hasText: 'Engineering' }).click()
          await dialog.locator('input[maxlength="128"]').fill('Build key')
          await dialog.getByText('openai_chat', { exact: true }).click()
          await dialog.locator('input[inputmode="decimal"]').fill('12.25')
          await button(dialog, labels.submit).click()
          await page.getByText(title, { exact: true }).waitFor()
          assert.deepEqual(changes, [{ method: 'POST', action: 'requests', body: {
            title, description: '', template_code: option.template_code, biz_type: option.biz_type,
            biz_detail: { source_quota_account_id: source, key_name: 'Build key', allowed_client_types: ['openai_chat'], amount_quota_eq: '12.25' }
          } }])
          assert.ok(!reads.some(request => request.action === 'tasks/pending'))
        } else {
          const panel = page.locator('.el-tab-pane:visible')
          const search = panel.getByPlaceholder(labels.title)
          await search.fill('Team')
          await Promise.all([page.waitForResponse(res => res.url().includes('keyword=Team')), search.press('Enter')])
          await panel.locator('.el-pagination .btn-next').click()
          await button(panel, labels.askFinance).click()
          const prompt = page.locator('.el-message-box:visible')
          await prompt.locator('button.el-button--primary').click()
          await panel.getByText(labels.funding.pending).waitFor()
          assert.deepEqual(changes, [{ method: 'POST', action: 'requests/43/funding', body: { expected_version: 1 } }])
          assert.ok(await button(panel, labels.actions.approved).isDisabled())
          assert.ok(await button(panel, labels.actions.rejected).isDisabled())
          funding = 'approved'
          await search.press('Enter')
          await panel.getByText(title + ' 1', { exact: true }).waitFor()
          await panel.locator('.el-pagination .btn-next').click()
          await button(panel, labels.confirmOriginal).click()
          await prompt.locator('textarea').fill('  Confirm after receipt  ')
          await prompt.locator('button.el-button--primary').click()
          await panel.getByText(title + ' 1', { exact: true }).waitFor()
          assert.equal(changes.length, 2)
          assert.equal(changes[1].method, 'PUT')
          assert.equal(changes[1].action, 'requests/43/approve')
          const { decision_id, ...body } = changes[1].body
          assert.match(decision_id, /^[A-Za-z0-9_.:-]{12,96}$/)
          assert.deepEqual(body, { expected_version: 3, expected_step: 1, comment: 'Confirm after receipt' })
          const requests = reads.filter(r => r.action === 'tasks/pending')
          assert.ok(requests.filter(r => r.page === '2').every(r => r.keyword === 'Team' && r.per_page === '20'))
          assert.equal(requests.at(-1).page, '1')
          assert.equal(requests.at(-1).keyword, 'Team')
        }
        results.push({ role, language, kind: 'employee-quota-approval', passed: true })
      } finally {
        await context.close()
      }
    }
  }
}
