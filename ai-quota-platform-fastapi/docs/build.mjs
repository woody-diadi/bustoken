/** Build and validate offline documentation from reviewed Markdown and pinned Git contracts. */

// 只使用本地 Git/Markdown/SQL 契约构建文档，避免构建阶段依赖应用启动或外网服务。
// 复用 node:crypto 的正式接口，避免在本模块复制其实现
import { createHash } from 'node:crypto'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { existsSync, readFileSync, readdirSync, writeFileSync } from 'node:fs'
// 复用 node:module 的正式接口，避免在本模块复制其实现
import { createRequire } from 'node:module'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import path from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath, pathToFileURL } from 'node:url'

// 固定文档目录和仓库根目录，所有输入输出都从这两个边界解析。
const directory = path.dirname(fileURLToPath(import.meta.url))
// 经 path.resolve 准备 repository，供后续状态判断或输出复用
const repository = path.resolve(directory, '../..')

// `--check` 只报告生成物过期，不覆盖已审阅的离线文档。
const manifest = JSON.parse(readFileSync(path.join(directory, 'documentation.json'), 'utf8'))
// 经 process.argv.includes 准备 check，供后续状态判断或输出复用
const check = process.argv.includes('--check')
// 经 createRequire 准备 require，供后续状态判断或输出复用
const require = createRequire(import.meta.url)
// 经 [directory, process.env.DOCS_NODE_MODULES].filter 准备 lookup，供后续状态判断或输出复用
const lookup = [directory, process.env.DOCS_NODE_MODULES].filter(Boolean)
// 经 import 准备 { Marked }，供后续状态判断或输出复用
const { Marked } = await import(pathToFileURL(require.resolve('marked', { paths: lookup })).href)
// 这些集合在一次构建内累积校验错误、确定输出和保留输入来源。
const tick = String.fromCharCode(96)
// 固定 errors 的成员与顺序，使后续处理有明确输入范围
const errors = []
// 经 Map 准备 outputs，供后续状态判断或输出复用
const outputs = new Map()
// 经 Map 准备 sources，供后续状态判断或输出复用
const sources = new Map()
// 为 escape 固定可复用的处理边界，调用时再执行函数体
const escape = (value) => String(value).replace(/[&<>"']/g, (char) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]
))
// 为 cell 固定可复用的处理边界，调用时再执行函数体
const cell = (value) => String(value ?? '').replaceAll('|', '\\|').replace(/\s+/g, ' ').trim()
// 为 inline 固定可复用的处理边界，调用时再执行函数体
const inline = (value) => tick + cell(value) + tick
// 为 slug 固定可复用的处理边界，调用时再执行函数体
const slug = (value) => value.toLowerCase().replace(/<[^>]*>/g, '')
  .replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s+/g, '-')

/** Read reviewed contracts by content hash without requiring private Git history. */
function committed(relative) {
  // LF-normalized hashes are stable across Windows checkouts and bind docs to reviewed local contracts.
  const expected = manifest.contract_sha256?.[relative]
  // 根据 expected 区分处理路径，只推进当前适用的逻辑
  if (expected) {
    // 经 readFileSync(path.join(repository, relative), 'utf8').… 准备 content，供后续状态判断或输出复用
    const content = readFileSync(path.join(repository, relative), 'utf8').replaceAll('\r\n', '\n')
    // 经 createHash('sha256').update(content, 'utf8').digest 准备 actual，供后续状态判断或输出复用
    const actual = createHash('sha256').update(content, 'utf8').digest('hex')
    // 根据 actual、expected 区分处理路径，只推进当前适用的逻辑
    if (actual !== expected) throw new Error('Reviewed contract hash mismatch: ' + relative)
    // 将 content 交还调用方，结束本次处理路径
    return content
  }
  throw new Error('Missing reviewed contract hash: ' + relative)
}

// 只读取经过哈希审核或固定提交的契约，未经确认的工作区变动会停止构建。
const prefix = manifest.repository_application_path + '/docs/'
// 经 JSON.parse 准备 contract，供后续状态判断或输出复用
const contract = JSON.parse(committed(prefix + 'openapi/quota_eq_backend_openapi.json'))
// 经 committed 准备 ddl，供后续状态判断或输出复用
const ddl = committed(prefix + 'sql/full/initial_schema.sql')
// 经 Object.entries(contract.paths).flatMap 准备 operations，供后续状态判断或输出复用
const operations = Object.entries(contract.paths).flatMap(([url, entry]) => (
  Object.entries(entry).filter(([method]) => /^(get|post|put|patch|delete|head|options)$/.test(method))
    .map(([method, operation]) => ({ url, method: method.toUpperCase(), ...operation }))
))
// 经 [...ddl.matchAll(/CREATE TABLE (\w+) \(([\s\S]*?)\n\)(… 准备 tables，供后续状态判断或输出复用
const tables = [...ddl.matchAll(/CREATE TABLE (\w+) \(([\s\S]*?)\n\)([^\n]*);/g)]
  .map((match) => ({
    name: match[1],
    comment: /COMMENT='((?:[^']|'')*)'/.exec(match[3])?.[1]?.replaceAll("''", "'") || '',
    columns: match[2].split('\n').filter((line) => /^\s+\w+\s+(?:BIGINT|INTEGER|SMALLINT|TINYINT|VARCHAR|CHAR|TEXT|LONGTEXT|MEDIUMTEXT|JSON|DATETIME|DATE|DECIMAL|NUMERIC|FLOAT|DOUBLE|BOOL|BLOB|BINARY|VARBINARY|ENUM|TIMESTAMP)/i.test(line)).length,
  }))
// 根据 tables、length、operations 区分处理路径，只推进当前适用的逻辑
if (!tables.length || !operations.length) throw new Error('Pinned contracts produced an empty inventory')

/** Produce exact operation/table indexes; preserve source tags and SQL comments. */
function inventory(kind, language) {
  // 根据 kind 区分处理路径，只推进当前适用的逻辑
  if (kind === 'endpoints') {
    // 保存 columns 的阶段状态，供 build 后续判断与输出使用
    const columns = language === 'zh' ? ['方法', '路径', '标签', '请求体 schema'] : ['Method', 'Path', 'Tag', 'Body schema']
    // 经 operations.map 准备 rows，供后续状态判断或输出复用
    const rows = operations.map((operation) => {
      // 保存 body 的阶段状态，供 build 后续判断与输出使用
      const body = operation.requestBody?.content || {}
      // 保存 schema 的阶段状态，供 build 后续判断与输出使用
      const schema = body['application/json']?.schema || Object.values(body)[0]?.schema
      // 保存 reference 的阶段状态，供 build 后续判断与输出使用
      const reference = schema?.$ref?.split('/').pop() || schema?.type || '—'
      // 将 operation、method、inline、url、cell 交还调用方，结束本次处理路径
      return [operation.method, inline(operation.url), cell((operation.tags || []).join(', ')), inline(reference)]
    })
    // 保存 summary 的阶段状态，供 build 后续判断与输出使用
    const summary = language === 'zh'
      ? '共 ' + Object.keys(contract.paths).length + ' 个路径、' + rows.length + ' 个操作、'
        + Object.keys(contract.components.schemas).length + ' 个 schema。'
      : Object.keys(contract.paths).length + ' paths, ' + rows.length + ' operations, '
        + Object.keys(contract.components.schemas).length + ' schemas.'
    // 将 summary、markdownTable、columns、rows 交还调用方，结束本次处理路径
    return summary + '\n\n' + markdownTable(columns, rows)
  }
  // 保存 columns 的阶段状态，供 build 后续判断与输出使用
  const columns = language === 'zh' ? ['表名', '字段数', 'SQL 注释'] : ['Table', 'Columns', 'SQL comment']
  // 将 language、tables、length、markdownTable、columns 交还调用方，结束本次处理路径
  return (language === 'zh' ? '共 ' + tables.length + ' 张业务表。' : tables.length + ' application tables.')
    + '\n\n' + markdownTable(columns, tables.map((table) => [
      inline(table.name), table.columns, cell(table.comment),
    ]))
}

/** Serialize an inventory as a readable Markdown table. */
function markdownTable(columns, rows) {
  // 将 columns、map、rows、row、join 交还调用方，结束本次处理路径
  return [columns, columns.map(() => '---'), ...rows].map((row) => '| ' + row.join(' | ') + ' |').join('\n')
}

/** Store deterministic changes or report stale generated output in check mode. */
function output(filename, content) {
  // 经 path.resolve 准备 target，供后续状态判断或输出复用
  const target = path.resolve(directory, filename)
  // 通过 outputs.set 完成 build 此阶段的边界操作
  outputs.set(target, content)
  // 保存 existing 的阶段状态，供 build 后续判断与输出使用
  const existing = existsSync(target) ? readFileSync(target, 'utf8').replaceAll('\r\n', '\n') : ''
  // 根据 existing、content 区分处理路径，只推进当前适用的逻辑
  if (existing === content) return
  // 根据 check 区分处理路径，只推进当前适用的逻辑
  if (check) errors.push('Stale generated file: ' + filename)
  // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
  else writeFileSync(target, content, 'utf8')
}

// 先更新 Markdown 中的契约索引，再把所有页面渲染为自包含 HTML。
for (const page of manifest.pages) {
  // 逐项处理 ，限定本轮处理的输入范围
  for (const language of ['zh', 'en']) {
    // 保存 filename 的阶段状态，供 build 后续判断与输出使用
    const filename = page[language]
    // 经 readFileSync(path.join(directory, filename), 'utf8').r… 准备 markdown，供后续状态判断或输出复用
    let markdown = readFileSync(path.join(directory, filename), 'utf8').replaceAll('\r\n', '\n')
    // 根据 markdown、trim 区分处理路径，只推进当前适用的逻辑
    if (!markdown.trim()) throw new Error('Empty document: ' + filename)
    // 逐项处理 ，限定本轮处理的输入范围
    for (const kind of ['endpoints', 'tables']) {
      // 经 RegExp 准备 pattern，供后续状态判断或输出复用
      const pattern = new RegExp('<!-- ' + kind + ':start -->[\\s\\S]*?<!-- ' + kind + ':end -->')
      // 根据 pattern、test、markdown 区分处理路径，只推进当前适用的逻辑
      if (pattern.test(markdown)) {
        // 同步 markdown 的阶段状态，使后续读取反映本次处理结果
        markdown = markdown.replace(pattern, '<!-- ' + kind + ':start -->\n'
          + inventory(kind, language) + '\n<!-- ' + kind + ':end -->')
      }
    }
    // 通过 output 完成 build 此阶段的边界操作
    output(filename, markdown)
    // 通过 sources.set 完成 build 此阶段的边界操作
    sources.set(path.resolve(directory, filename), markdown)
  }
}

/** Resolve relative Markdown links to offline pages or their original repository paths. */
function webLink(href, filename, language) {
  // 根据 test、href 区分处理路径，只推进当前适用的逻辑
  if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(href)) return href
  // 经 href.split 准备 [location, fragment]，供后续状态判断或输出复用
  const [location, fragment] = href.split('#')
  // 根据 location 区分处理路径，只推进当前适用的逻辑
  if (!location) return '#' + language + '-' + fragment
  // 经 location.split 准备 [pathname, query]，供后续状态判断或输出复用
  const [pathname, query] = location.split('?')
  // 经 path.resolve 准备 resolved，供后续状态判断或输出复用
  const resolved = path.resolve(path.dirname(path.join(directory, filename)), decodeURI(pathname))
  // 经 manifest.pages.find 准备 page，供后续状态判断或输出复用
  const page = manifest.pages.find((item) => ['zh', 'en'].some((lang) => (
    path.resolve(directory, item[lang]) === resolved
  )))
  // 根据 page 区分处理路径，只推进当前适用的逻辑
  if (page) {
    // 保存 targetLanguage 的阶段状态，供 build 后续判断与输出使用
    const targetLanguage = resolved === path.resolve(directory, page.en) ? 'en' : 'zh'
    // 将 page、id、targetLanguage、fragment 交还调用方，结束本次处理路径
    return page.id + '.html?lang=' + targetLanguage + (fragment ? '#' + targetLanguage + '-' + fragment : '')
  }
  // 根据 resolved、path、join、directory 区分处理路径，只推进当前适用的逻辑
  if (resolved === path.join(directory, 'README.md')) return 'index.html?lang=' + language
  // 将 path、relative、join、directory、resolved 交还调用方，结束本次处理路径
  return path.relative(path.join(directory, 'website'), resolved).replaceAll('\\', '/')
    + (query ? '?' + query : '') + (fragment ? '#' + fragment : '')
}

/** Render one language with stable, distinct heading anchors and translated link destinations. */
function render(page, language) {
  // 固定 toc 的成员与顺序，使后续处理有明确输入范围
  const toc = []
  // 经 Map 准备 counts，供后续状态判断或输出复用
  const counts = new Map()
  // 固定 renderer 的成员与顺序，使后续处理有明确输入范围
  const renderer = {
    // 定义方法 heading，由调用方按声明参数触发
    heading(token) {
      // 经 this.parser.parseInline 准备 text，供后续状态判断或输出复用
      const text = this.parser.parseInline(token.tokens)
      // 经 slug 准备 base，供后续状态判断或输出复用
      const base = slug(token.text)
      // 保存 occurrence 的阶段状态，供 build 后续判断与输出使用
      const occurrence = counts.get(base) || 0
      // 通过 counts.set 完成 build 此阶段的边界操作
      counts.set(base, occurrence + 1)
      // 保存 id 的阶段状态，供 build 后续判断与输出使用
      const id = language + '-' + base + (occurrence ? '-' + occurrence : '')
      // 根据 token、depth 区分处理路径，只推进当前适用的逻辑
      if (token.depth === 2 || token.depth === 3) toc.push({ id, text, depth: token.depth })
      // 将 token、depth、id、text 交还调用方，结束本次处理路径
      return '<h' + token.depth + ' id="' + id + '">' + text + '</h' + token.depth + '>\n'
    },
    // 定义方法 link，由调用方按声明参数触发
    link(token) {
      // 经 webLink 准备 href，供后续状态判断或输出复用
      const href = webLink(token.href, page[language], language)
      // 将 escape、href、token、title、parser 交还调用方，结束本次处理路径
      return '<a href="' + escape(href) + '"'
        + (token.title ? ' title="' + escape(token.title) + '"' : '') + '>'
        + this.parser.parseInline(token.tokens) + '</a>'
    },
  }
  // 经 Marked 准备 parser，供后续状态判断或输出复用
  const parser = new Marked({ gfm: true, renderer })
  // 经 parser.parse(sources.get(path.resolve(directory, page[… 准备 content，供后续状态判断或输出复用
  const content = parser.parse(sources.get(path.resolve(directory, page[language])))
    .replaceAll('<table>', '<div class="table-wrap"><table>')
    .replaceAll('</table>', '</table></div>')
  // 将 content、toc 交还调用方，结束本次处理路径
  return { content, toc }
}

/** Build accessible shared navigation; page and section filters work without a server. */
function navigation(current, rendered) {
  // 经 manifest.pages.map((page) => '<a class="page-link' + (… 准备 pages，供后续状态判断或输出复用
  const pages = manifest.pages.map((page) => '<a class="page-link' + (page.id === current ? ' active' : '')
    + '" href="' + page.id + '.html" data-zh="' + escape(page.titles[0]) + '" data-en="'
    + escape(page.titles[1]) + '"' + (page.id === current ? ' aria-current="page"' : '') + '>'
    + escape(page.titles[0]) + '</a>').join('\n')
  // 保存 sections 的阶段状态，供 build 后续判断与输出使用
  const sections = rendered ? ['zh', 'en'].map((language) => (
    '<div class="section-links" data-language="' + language + '"' + (language === 'en' ? ' hidden' : '') + '>'
    + rendered[language].toc.map((item) => '<a class="section-link depth-' + item.depth + '" href="#'
      + item.id + '">' + item.text + '</a>').join('') + '</div>'
  )).join('') : ''
  // 将 pages、sections 交还调用方，结束本次处理路径
  return '<details class="navigation" open><summary data-zh="文档导航" data-en="Navigation">文档导航</summary>'
    + '<label class="search-label" for="doc-search" data-zh="查找页面或章节" data-en="Find page or section">'
    + '查找页面或章节</label><input id="doc-search" type="search" autocomplete="off" placeholder="搜索 / Search">'
    + '<nav aria-label="Documentation">' + pages + '</nav><div class="section-heading" data-zh="本页目录"'
    + ' data-en="On this page">本页目录</div>' + sections + '</details>'
}

/** Compose self-contained, responsive pages that require no CDN or remote resources. */
function shell(page, content, rendered) {
  // 保存 title 的阶段状态，供 build 后续判断与输出使用
  const title = page ? page.titles[0] + ' · ' + page.titles[1] : '文档中心 · Documentation'
  // 将 title、manifest、version、navigation、page 交还调用方，结束本次处理路径
  return '<!doctype html>\n<html lang="zh-CN"><head><meta charset="utf-8">'
    + '<meta name="viewport" content="width=device-width, initial-scale=1">'
    + '<meta name="color-scheme" content="light"><title>' + title + ' | Bustoken</title>'
    + '<link rel="stylesheet" href="assets/docs.css"><script src="assets/docs.js" defer></script></head><body>'
    + '<a class="skip-link" href="#main">跳到正文 / Skip to content</a>'
    + '<header class="topbar"><a class="brand" href="index.html"><span class="brand-mark">B</span>'
    + 'Bustoken <span class="brand-caption">DOCS</span></a><div class="top-actions"><span class="version">v'
    + manifest.version + '</span><button id="language-toggle" type="button" aria-label="Switch language">'
    + 'English</button><button id="print-page" type="button" data-zh="打印" data-en="Print">打印</button>'
    + '</div></header><div class="layout"><aside>' + navigation(page?.id, rendered) + '</aside>'
    // 源码核对与可选部署证据分别展示，文档更新不能证明环境已部署。
    + '<main id="main" tabindex="-1">' + content + '<footer><span data-zh="后端 app 目录 Git 树" data-en="Backend app Git tree">'
    + '后端 app 目录 Git 树</span> <code>' + manifest.application_tree.slice(0, 12) + '</code>'
    + (manifest.deployed_commit ? '<p><span data-zh="本批已部署提交" data-en="Deployed commit for this batch">'
      + '本批已部署提交</span> <code>' + escape(manifest.deployed_commit.slice(0, 12)) + '</code></p>' : '')
    + '<p><span data-zh="文档核对日期" data-en="Documentation reviewed on">文档核对日期</span> '
    + escape(manifest.reviewed_on) + '</p>'
    + '<p data-zh="正文以 Markdown 维护 · 本站可离线阅读" data-en="Maintained in Markdown · Available offline">'
    + '正文以 Markdown 维护 · 本站可离线阅读</p></footer></main></div></body></html>\n'
}

/** Build the landing page around the first usable enterprise workflow. */
function home(language) {
  // 保存 zh 的阶段状态，供 build 后续判断与输出使用
  const zh = language === 'zh'
  // 首页展示的审阅日期和版本从清单读取，避免文档基线更新后只改正文。
  const cards = manifest.pages.map((page, index) => '<a class="doc-card" href="' + page.id + '.html?lang='
    + language + '"><span class="card-number">' + String(index + 1).padStart(2, '0') + '</span><h2>'
    + escape(page.titles[zh ? 0 : 1]) + '</h2><span aria-hidden="true">↗</span></a>').join('')
  // 保存 steps 的阶段状态，供 build 后续判断与输出使用
  const steps = zh ? ['部署并检查授权', '创建企业与组织', '接入供给与模型', '发布计价与路由', '分配额度并领取 Key', '请求成功并核对入账']
    : ['Deploy and check licensing', 'Create the organization', 'Connect supply and models', 'Publish pricing and routing',
      'Allocate quota and claim a key', 'Call and verify accounting']
  // 将 language、zh、manifest、version、reviewed_on 交还调用方，结束本次处理路径
  return '<section class="doc-panel home-panel" data-language="' + language + '"' + (!zh ? ' hidden' : '')
    + '><p class="eyebrow">BUSTOKEN / DOCUMENTATION</p><h1>' + (zh ? '从部署成功<br>到企业真正用起来。'
      : 'From a running deployment<br>to a working enterprise.') + '</h1><p class="hero-copy">'
    + (zh ? '按当前实现重建的操作与技术文档。配置供给、授权使用，追踪每一次调用和每一笔费用。'
      : 'Guides grounded in the current implementation. Connect supply, authorize use, and trace requests and costs.')
    + '</p><div class="hero-actions"><a class="primary-link" href="manual.html?lang=' + language + '">'
    + (zh ? '从零配置到首次调用 →' : 'Configure your first request →')
    + '</a><a href="deploy.html?lang=' + language + '">' + (zh ? '先部署服务' : 'Deploy the services')
    // 首页主题数与清单一致，新验收专题不再遗漏在固定数量中。
     + '</a></div><div class="baseline-note">' + (zh ? manifest.version + ' · ' + manifest.reviewed_on + ' 核对 · ' + manifest.pages.length + ' 个主题 · 中英文'
       : manifest.version + ' · Reviewed ' + manifest.reviewed_on + ' · ' + manifest.pages.length + ' topics · Chinese & English')
    + '</div><div class="baseline-note"><p>'
    + (zh ? '源码按 AGPL-3.0-only 发布。客户端校验源码可修改，签发工具和私钥留在私有签发环境。社区默认 5 个计入授权人数的账号，固定抵扣一个有效系统管理员。'
      : 'Source is licensed under AGPL-3.0-only. Client verification source is modifiable; operational signing tools and private keys remain private. The Community policy permits five counted accounts after excluding one eligible system administrator.')
    + '</p><p><a href="../' + (zh ? 'operations/' : 'en/operations/') + 'licensing-lifecycle.md">'
    + (zh ? '授权预览、导入与恢复' : 'License preview, import and recovery') + '</a></p></div>'
    + '<ol class="setup-path">' + steps.map((step) => '<li>' + step + '</li>').join('')
    + '</ol><div class="cards">' + cards + '</div><div class="ledger-note"><h2>'
    + (zh ? '三种数值，分别解释。' : 'Three values, distinct meanings.') + '</h2><p>'
    + (zh ? 'QUOTA-EQ 管内部预算；上游余额与窗口管可用性；实际成本按合同与正式账单入账。'
      : 'QUOTA-EQ governs internal budgets. Provider balances and windows govern availability. Contracts and statements establish monetary cost.')
    + '</p></div></section>'
}

// 每个页面生成中英文两个版本，并复用同一套导航和内容结构。
for (const page of manifest.pages) {
  // 固定 rendered 的成员与顺序，使后续处理有明确输入范围
  const rendered = { zh: render(page, 'zh'), en: render(page, 'en') }
  // 经 ['zh', 'en'].map((language) => '<article class="doc-pa… 准备 body，供后续状态判断或输出复用
  const body = ['zh', 'en'].map((language) => '<article class="doc-panel" data-language="' + language
    + '"' + (language === 'en' ? ' hidden' : '') + '>' + rendered[language].content + '</article>').join('')
  // 通过 output 完成 build 此阶段的边界操作
  output('website/' + page.id + '.html', shell(page, body, rendered))
}
// 首页不依赖具体文档页，直接呈现工作流入口和双语导航。
output('website/index.html', shell(null, home('zh') + home('en'), null))

/** Check local destinations without following external URLs or making network requests. */
function validateLink(href, filename) {
  // 根据 test、href 区分处理路径，只推进当前适用的逻辑
  if (/^(?:[a-z][a-z0-9+.-]*:|\/\/)/i.test(href)) return
  // 经 href.replaceAll 准备 decoded，供后续状态判断或输出复用
  const decoded = href.replaceAll('&amp;', '&')
  // 经 decoded.split 准备 [location, fragment]，供后续状态判断或输出复用
  const [location, fragment] = decoded.split('#')
  // 保存 target 的阶段状态，供 build 后续判断与输出使用
  const target = location.split('?')[0]
  // 保存 resolved 的阶段状态，供 build 后续判断与输出使用
  const resolved = target ? path.resolve(path.dirname(filename), decodeURI(target)) : filename
  // 根据 existsSync、resolved、outputs、has 区分处理路径，只推进当前适用的逻辑
  if (!existsSync(resolved) && !outputs.has(resolved)) {
    // 经 errors.push 累积本轮成员，让后续处理使用完整列表
    errors.push('Broken link in ' + path.relative(directory, filename) + ': ' + href)
    // 在此路径提前结束，避免继续执行后续不适用步骤
    return
  }
  // 根据 fragment、resolved、endsWith 区分处理路径，只推进当前适用的逻辑
  if (fragment && resolved.endsWith('.html')) {
    // 保存 html 的阶段状态，供 build 后续判断与输出使用
    const html = outputs.get(resolved) || readFileSync(resolved, 'utf8')
    // 根据 html、includes、decodeURI、fragment 区分处理路径，只推进当前适用的逻辑
    if (!html.includes('id="' + decodeURI(fragment) + '"')) errors.push('Missing anchor: ' + href)
  }
}

// 递归收集现行 Markdown；不跟随符号链接，也不把历史正文视作当前契约。
function collectMarkdown(folder) {
  // 只扫描现行文档，排除依赖和生成网页；根目录归档索引在下方单独校验。
  for (const entry of readdirSync(folder, { withFileTypes: true })) {
    // 经 path.join 准备 absolute，供后续状态判断或输出复用
    const absolute = path.join(folder, entry.name)
    // 根据 entry、isDirectory、includes、name 区分处理路径，只推进当前适用的逻辑
    if (entry.isDirectory() && !['node_modules', 'website'].includes(entry.name)) {
      // 通过 collectMarkdown 完成 build 此阶段的边界操作
      collectMarkdown(absolute)
    // 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
    } else if (entry.isFile() && entry.name.endsWith('.md') && !sources.has(absolute)) {
      // 保留前面已更新的 API/数据库目录，其他正文读取工作区现行文件。
      sources.set(absolute, readFileSync(absolute, 'utf8').replaceAll('\r\n', '\n'))
    }
  }
}

// 运维、专题和流程图源文档同样进入链接、空文件及 JSON 示例校验。
collectMarkdown(directory)
// Root project guides are validated in both languages together with the application docs.
for (const filename of [
  '../README.md', '../README_zh.md', '../../README.md', '../../README.zh-CN.md',
  '../../QUICKSTART.md', '../../QUICKSTART.en.md', '../../CONTRIBUTING.md', '../../CONTRIBUTING.en.md',
  '../../SUPPORT.md', '../../SUPPORT.en.md', '../../SECURITY.md', '../../SECURITY.en.md',
  '../../CHANGELOG.md', '../../CHANGELOG.zh-CN.md', '../../THIRD_PARTY_NOTICES.md', '../../THIRD_PARTY_NOTICES.en.md',
  '../../AGENTS.md', '../../AGENTS.zh-CN.md', '../../.github/PULL_REQUEST_TEMPLATE.md',
]) {
  const absolute = path.resolve(directory, filename)
  sources.set(absolute, readFileSync(absolute, 'utf8').replaceAll('\r\n', '\n'))
}
// 经 Marked 准备 markdownParser，供后续状态判断或输出复用
const markdownParser = new Marked()
// 逐项处理 sources，限定本轮处理的输入范围
for (const [filename, source] of sources) {
  // 根据 source、trim 区分处理路径，只推进当前适用的逻辑
  if (!source.trim()) errors.push('Empty source: ' + filename)
  // 通过 markdownParser.walkTokens 完成 build 此阶段的边界操作
  markdownParser.walkTokens(markdownParser.lexer(source), (token) => {
    // 根据 token、type 区分处理路径，只推进当前适用的逻辑
    if (token.type === 'link' || token.type === 'image') validateLink(token.href, filename)
    // 根据 token、type、lang 区分处理路径，只推进当前适用的逻辑
    if (token.type === 'code' && token.lang === 'json') {
      // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
      try { JSON.parse(token.text) } catch { errors.push('Invalid JSON example: ' + filename) }
    }
  })
}
// 最后检查生成 HTML 的锚点唯一性及所有本地资源链接。
for (const [filename, html] of outputs) {
  // 根据 filename、endsWith 区分处理路径，只推进当前适用的逻辑
  if (!filename.endsWith('.html')) continue
  // 经 [...html.matchAll(/\bid="([^"]+)"/g)].map 准备 ids，供后续状态判断或输出复用
  const ids = [...html.matchAll(/\bid="([^"]+)"/g)].map((match) => match[1])
  // 根据 Set、ids、size、length 区分处理路径，只推进当前适用的逻辑
  if (new Set(ids).size !== ids.length) errors.push('Duplicate HTML anchors: ' + filename)
  // 逐项处理 html、matchAll，限定本轮处理的输入范围
  for (const match of html.matchAll(/\b(?:href|src)="([^"]+)"/g)) validateLink(match[1], filename)
}
// 根据 errors、length 区分处理路径，只推进当前适用的逻辑
if (errors.length) {
  // 通过 process.stderr.write 输出此处的诊断或检查结果
  process.stderr.write(errors.join('\n') + '\n')
  // 同步 process.exitCode 的阶段状态，使后续读取反映本次处理结果
  process.exitCode = 1
// 为前面未命中的条件提供此处理路径，避免沿用不适用的分支状态
} else {
  // 通过 process.stdout.write 输出此处的诊断或检查结果
  process.stdout.write((check ? 'Checked' : 'Built') + ': ' + sources.size + ' Markdown documents, '
    + (manifest.pages.length + 1) + ' HTML pages, '
    + operations.length + ' API operations, ' + tables.length + ' tables; links and JSON examples valid.\n')
}
