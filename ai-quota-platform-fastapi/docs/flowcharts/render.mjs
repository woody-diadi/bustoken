/** Render the reviewed Markdown diagrams into offline SVG and HTML artifacts. */
// 文件路径限定在当前图册目录；依赖也可由环境变量指向本机已有安装。
import { createHash, randomUUID } from 'node:crypto'
// 复用 node:fs 的正式接口，避免在本模块复制其实现
import { existsSync, mkdirSync, readFileSync, readdirSync, renameSync, unlinkSync, writeFileSync } from 'node:fs'
// 复用 node:module 的正式接口，避免在本模块复制其实现
import { createRequire } from 'node:module'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import path from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// 固定输出命名，不启动应用、不连接数据库、不在浏览器加载远程资源。
const root = path.dirname(fileURLToPath(import.meta.url))
// 经 createRequire 准备 require，供后续状态判断或输出复用
const require = createRequire(import.meta.url)
// 经 process.argv.includes 准备 check，供后续状态判断或输出复用
const check = process.argv.includes('--check')
// 图册与文档网站使用同一个审核日期和参考提交，避免维护两份基线。
const documentation = JSON.parse(readFileSync(path.join(root, '../documentation.json'), 'utf8'))
// 保存 baseline 的阶段状态，供 render 后续判断与输出使用
const baseline = documentation.application_tree
// 保存 reviewedOn 的阶段状态，供 render 后续判断与输出使用
const reviewedOn = documentation.reviewed_on
// 为 digest 固定可复用的处理边界，调用时再执行函数体
const digest = value => createHash('sha256').update(value).digest('hex')
// 为 read 固定可复用的处理边界，调用时再执行函数体
const read = name => readFileSync(path.join(root, name), 'utf8').replaceAll('\r\n', '\n')
// 为 escape 固定可复用的处理边界，调用时再执行函数体
const escape = value => String(value).replace(/[&<>"']/g, char => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[char]))
// 固定 documents 的成员与顺序，使后续处理有明确输入范围
const documents = ['README.md', ...readdirSync(root).filter(name => /^\d\d-.+\.md$/.test(name)).sort()]
// 经 Object.fromEntries 准备 inputs，供后续状态判断或输出复用
const inputs = Object.fromEntries(documents.map(name => [name, digest(read(name))]))
// 经 path.join 准备 manifestPath，供后续状态判断或输出复用
const manifestPath = path.join(root, 'manifest.json')
// 渲染依赖变化也必须使离线检查失败，防止使用旧版渲染产物冒充新版。
const dependencyInputs = Object.fromEntries(['package.json', 'package-lock.json'].map(name => [name, digest(read(name))]))

// --check 只验证源与交付文件摘要，既不重写文件也不需要浏览器或第三方依赖。
if (check) {
  // 经 JSON.parse 准备 manifest，供后续状态判断或输出复用
  const manifest = JSON.parse(readFileSync(manifestPath, 'utf8'))
  // 固定 errors 的成员与顺序，使后续处理有明确输入范围
  const errors = []
  // 基线变动必须重新生成图册；只改日期不能绕过交付物检查。
  if (manifest.baseline !== baseline || manifest.reviewedOn !== reviewedOn) errors.push('Documentation baseline changed; rebuild the atlas.')
  // 根据 JSON、stringify、dependencyInputs、manifest、dependencies 区分处理路径，只推进当前适用的逻辑
  if (JSON.stringify(dependencyInputs) !== JSON.stringify(manifest.dependencies)) errors.push('Renderer dependencies changed; rebuild the atlas.')
  // 根据 JSON、stringify、inputs、manifest 区分处理路径，只推进当前适用的逻辑
  if (JSON.stringify(inputs) !== JSON.stringify(manifest.inputs)) errors.push('Markdown sources changed; rebuild the atlas.')
  // 逐项处理 Object、entries、manifest、outputs，限定本轮处理的输入范围
  for (const [name, hash] of Object.entries(manifest.outputs)) {
    // 根据 existsSync、path、join、root、name 区分处理路径，只推进当前适用的逻辑
    if (!existsSync(path.join(root, name)) || digest(read(name)) !== hash) errors.push('Missing or changed output: ' + name)
  }
  // 已收敛的旧图不能遗留在交付目录中，使读者误认为仍是现行图册。
  for (const name of readdirSync(path.join(root, 'svg')).filter(name => name.endsWith('.svg'))) {
    // 根据 Object、hasOwn、manifest、outputs、name 区分处理路径，只推进当前适用的逻辑
    if (!Object.hasOwn(manifest.outputs, 'svg/' + name)) errors.push('Unlisted stale SVG: ' + name)
  }
  // 根据 manifest、rendererSha256、digest、read 区分处理路径，只推进当前适用的逻辑
  if (manifest.rendererSha256 !== digest(read('render.mjs'))) errors.push('Renderer changed; rebuild the atlas.')
  // 根据 errors、length 区分处理路径，只推进当前适用的逻辑
  if (errors.length) throw new Error(errors.join('\n'))
  // 通过 process.stdout.write 输出此处的诊断或检查结果
  process.stdout.write('Checked ' + manifest.diagrams.length + ' diagrams; source and offline artifact hashes match.\n')
  // 通过 process.exit 完成 render 此阶段的边界操作
  process.exit(0)
}

// 显式依赖目录优先，允许隔离恢复锁定版本而不覆盖本机已有安装；下方仍严格检查安全版本。
const lookup = [...(process.env.FLOWCHART_NODE_MODULES || '').split(path.delimiter).filter(Boolean), root, path.dirname(root)]
// 经 require 准备 { Marked }，供后续状态判断或输出复用
const { Marked } = require(require.resolve('marked', { paths: lookup }))
// 经 require 准备 { chromium }，供后续状态判断或输出复用
const { chromium } = require(require.resolve('playwright', { paths: lookup }))
// 经 require 准备 { build }，供后续状态判断或输出复用
const { build } = require(require.resolve('esbuild', { paths: lookup }))
// 预打包 mermaid.min.js 内嵌旧版 DOMPurify，不受 npm override 约束。
// 从 core 入口现场打包，并将所有清理器导入固定到同一个已校验的 ESM 实例。
const mermaidFile = require.resolve('mermaid/dist/mermaid.core.mjs', { paths: lookup })
// DOMPurify 同样尊重显式隔离目录；版本与浏览器实际加载值仍须同时匹配锁定要求。
const domPurifyFile = path.join(path.dirname(require.resolve('dompurify', { paths: [...lookup, path.dirname(mermaidFile)] })), 'purify.es.mjs')
// 从 Mermaid 所在目录解析间接依赖，避免自定义依赖目录继续使用旧版工具包。
const { dompurify: expectedDomPurifyVersion, 'es-toolkit': expectedToolkitVersion } = JSON.parse(read('package.json')).overrides
const toolkitPackage = createRequire(mermaidFile).resolve('es-toolkit/package.json')
const toolkitVersion = JSON.parse(readFileSync(toolkitPackage, 'utf8')).version
if (toolkitVersion !== expectedToolkitVersion) {
  throw new Error(`Mermaid requires the pinned es-toolkit ${expectedToolkitVersion}, found ${toolkitVersion}. Run npm ci in docs/flowcharts and check FLOWCHART_NODE_MODULES.`)
}
// 保存 resolvedDomPurifyVersion 的阶段状态，供 render 后续判断与输出使用
const resolvedDomPurifyVersion = JSON.parse(readFileSync(path.join(path.dirname(domPurifyFile), '../package.json'), 'utf8')).version
// 根据 resolvedDomPurifyVersion、expectedDomPurifyVersion 区分处理路径，只推进当前适用的逻辑
if (resolvedDomPurifyVersion !== expectedDomPurifyVersion) throw new Error('Resolved DOMPurify version mismatch: expected ' + expectedDomPurifyVersion + ', got ' + resolvedDomPurifyVersion)
// 经 build 准备 mermaidBundle，供后续状态判断或输出复用
const mermaidBundle = await build({
  stdin: {
    contents: 'import mermaid from ' + JSON.stringify(mermaidFile) + '; import DOMPurify from "dompurify"; globalThis.mermaid = mermaid; globalThis.__atlasDOMPurifyVersion = DOMPurify.version;',
    resolveDir: root,
    sourcefile: 'atlas-mermaid-runtime.mjs',
    loader: 'js',
  },
  alias: { dompurify: domPurifyFile },
  bundle: true,
  platform: 'browser',
  format: 'iife',
  write: false,
})
// 经 chromium.launch 准备 browser，供后续状态判断或输出复用
const browser = await chromium.launch({ headless: true, ...(process.env.FLOWCHART_BROWSER ? { executablePath: process.env.FLOWCHART_BROWSER } : {}) })
// 固定 outputs 的成员与顺序，使后续处理有明确输入范围
const outputs = {}
// 固定 diagrams 的成员与顺序，使后续处理有明确输入范围
const diagrams = []
// 固定 pages 的成员与顺序，使后续处理有明确输入范围
const pages = []

/** Atomically replace changed artifacts and leave identical files untouched. */
function persist(name, content) {
  // 同内容不重复覆盖；临时文件在同一目录，避免读者看到半个 SVG/JSON。
  const target = path.join(root, name)
  // 根据 existsSync、target、read、name、content 区分处理路径，只推进当前适用的逻辑
  if (existsSync(target) && read(name) === content) return
  // 通过 mkdirSync 完成 render 此阶段的边界操作
  mkdirSync(path.dirname(target), { recursive: true })
  // 保存 temporary 的阶段状态，供 render 后续判断与输出使用
  const temporary = target + '.tmp-' + randomUUID()
  // 保存 created 的阶段状态，供 render 后续判断与输出使用
  let created = false
  // 执行受保护步骤，由 catch 或 finally 处理失败与收尾
  try {
    // 通过 writeFileSync 完成 render 此阶段的边界操作
    writeFileSync(temporary, content, { encoding: 'utf8', flag: 'wx' })
    // 同步 created 的阶段状态，使后续读取反映本次处理结果
    created = true
    // 通过 renameSync 完成 render 此阶段的边界操作
    renameSync(temporary, target)
    // 同步 created 的阶段状态，使后续读取反映本次处理结果
    created = false
  // 无论受保护步骤成功或失败，均在此完成最终收尾
  } finally {
    // 根据 created、existsSync、temporary 区分处理路径，只推进当前适用的逻辑
    if (created && existsSync(temporary)) unlinkSync(temporary)
  }
}

/** Persist deterministic artifacts and record their content hashes. */
function output(name, content) {
  // 文档、脚本和图片使用同一写入方法，清单只记录最终完整内容。
  persist(name, content)
  // 同步 outputs[name] 的阶段状态，使后续读取反映本次处理结果
  outputs[name] = digest(content)
}

/** Validate local document targets before rendering any source-derived links. */
function validateLink(href, filename) {
  // 外链只保留为链接，不请求；本地路径必须能解析到已有源或图册资源。
  if (/^(?:[a-z][a-z0-9+.-]*:|#|\/\/)/i.test(href)) return
  // 经 decodeURI 准备 target，供后续状态判断或输出复用
  const target = decodeURI(href.split('#')[0].split('?')[0])
  // 根据 target、existsSync、path、resolve、root 区分处理路径，只推进当前适用的逻辑
  if (!target || existsSync(path.resolve(root, target))) return
  // 根据 includes、target、test 区分处理路径，只推进当前适用的逻辑
  if (['index.html', 'manifest.json'].includes(target) || /^\d\d\.html$/.test(target)) return
  // 将此路径的失败交给调用方处理，避免按成功状态继续推进
  throw new Error('Broken local link in ' + filename + ': ' + href)
}

/** Translate links between Markdown chapters into their offline HTML counterparts. */
function webLink(href) {
  // 同目录章节跳到静态网页，源码证据保持原来的仓库相对路径。
  const [target, fragment] = href.split('#')
  // 根据 documents、includes、target 区分处理路径，只推进当前适用的逻辑
  if (documents.includes(target)) return (target === 'README.md' ? 'index' : target.slice(0, 2)) + '.html' + (fragment ? '#' + fragment : '')
  // 将 href 交还调用方，结束本次处理路径
  return href
}

// 本地静态样式提供目录、宽表滚动和可缩放图框；窄屏保留横向滚动。
const css = `/* 图册阅读布局：目录固定，图保持矢量原始清晰度。 */
:root{font-family:"Microsoft YaHei",system-ui,sans-serif;color:#172c41;background:#f2f5f8;line-height:1.7}*{box-sizing:border-box}body{margin:0}header{padding:24px 32px;background:#142d45;color:white}header a{color:#d6ecff;text-decoration:none}header p{margin:4px 0 0;color:#b8cfdf;font-size:13px}.layout{display:grid;grid-template-columns:245px minmax(0,1fr);max-width:1700px;margin:auto}aside{padding:24px 16px;position:sticky;top:0;height:100vh;overflow:auto}aside a{display:block;padding:7px 10px;color:#27445c;text-decoration:none;border-radius:6px}aside a.active{background:#dceaf5;font-weight:700}aside .section{font-size:12px;padding-left:18px}main{padding:32px;min-width:0;background:white}h1{font-size:30px;line-height:1.4}h2{margin-top:48px;padding-top:12px;border-top:1px solid #dce4ea;font-size:23px}h3{font-size:19px}a{color:#155e9a}p,li{max-width:1100px}code{background:#edf2f6;padding:2px 4px;border-radius:3px;font-size:0.9em;overflow-wrap:anywhere}pre{overflow:auto;background:#eef3f7;padding:16px}table{border-collapse:collapse;width:100%;font-size:14px}th,td{border:1px solid #dce4ea;text-align:left;vertical-align:top;padding:10px}th{background:#eaf1f7}.table-scroll{overflow:auto}.diagram{margin:22px 0;border:1px solid #bacddd;border-radius:8px;overflow:hidden}.tools{display:flex;align-items:center;gap:8px;padding:10px;background:#eaf2f8;flex-wrap:wrap}.tools strong{margin-right:auto;font-size:13px}.tools button{border:1px solid #a2b8cb;background:white;border-radius:5px;padding:5px 10px;cursor:pointer}.diagram-scroll{max-height:760px;overflow:auto;background:white;padding:14px}.diagram img{display:block;max-width:none;height:auto}.diagram details{padding:6px 12px;background:#f6f9fb;font-size:12px}.diagram pre{max-height:320px;margin:8px 0}footer{margin-top:48px;font-size:12px;color:#547087}.note{padding:12px 18px;border-left:4px solid #3982b6;background:#ecf5fa}@media(max-width:850px){.layout{display:block}aside{position:static;height:auto;padding:12px}aside .section{display:none}main{padding:18px}header{padding:20px}h1{font-size:25px}}@media print{aside,.tools button{display:none}.layout{display:block}.diagram-scroll{max-height:none;overflow:visible}.diagram img{width:100%!important}.diagram{break-inside:avoid}main{padding:0}header{color:#172c41;background:white}}
`
// 缩放只修改当前图片宽度；适应宽度不改写 SVG 或源图，展开源码便于复查。
const js = `// 使用事件委托避免给每幅图重复绑定监听器。
document.addEventListener('click',event=>{
  const button=event.target.closest('button[data-zoom]');if(!button)return;
  // 每张图片使用自己的原始宽度，宽图也可以恢复 100% 逐字查看。
  const figure=button.closest('.diagram'),img=figure.querySelector('img'),frame=figure.querySelector('.diagram-scroll');
  const natural=Number(img.dataset.width),current=img.getBoundingClientRect().width;
  const mode=button.dataset.zoom;
  const width=mode==='fit'?Math.min(natural,frame.clientWidth-28):mode==='reset'?natural:Math.max(200,current*(mode==='in'?1.25:0.8));
  img.style.width=width+'px';
});
`

// 执行受保护步骤，由 catch 或 finally 处理失败与收尾
try {
  // 渲染页面仅装入本地 Mermaid；拦截任何非 data/blob 外部请求。
  const page = await browser.newPage({ viewport: { width: 1800, height: 1000 } })
  // 通过 page.route 完成 render 此阶段的边界操作
  await page.route('**/*', route => route.abort())
  // 通过 page.setContent 完成 render 此阶段的边界操作
  await page.setContent('<html><head><meta charset="UTF-8"></head><body></body></html>')
  // 只注入内存中的单文件包，不写出或发布构建中间产物。
  await page.addScriptTag({ content: mermaidBundle.outputFiles[0].text })
  // 经 page.evaluate 准备 runtimeDomPurifyVersion，供后续状态判断或输出复用
  const runtimeDomPurifyVersion = await page.evaluate(() => globalThis.__atlasDOMPurifyVersion)
  // 根据 runtimeDomPurifyVersion、expectedDomPurifyVersion 区分处理路径，只推进当前适用的逻辑
  if (runtimeDomPurifyVersion !== expectedDomPurifyVersion) throw new Error('Browser DOMPurify version mismatch: expected ' + expectedDomPurifyVersion + ', got ' + runtimeDomPurifyVersion)
  // 通过 process.stdout.write 输出此处的诊断或检查结果
  process.stdout.write('Verified browser DOMPurify ' + runtimeDomPurifyVersion + ' matches the renderer override.\n')
  // 通过 page.evaluate 完成 render 此阶段的边界操作
  await page.evaluate(() => mermaid.initialize({ startOnLoad: false, securityLevel: 'strict', theme: 'base', deterministicIds: true, deterministicIDSeed: 'bustoken-atlas', fontFamily: 'Microsoft YaHei, sans-serif', themeVariables: { fontSize: '16px', primaryColor: '#eaf3fb', primaryTextColor: '#173750', primaryBorderColor: '#5f8eae', lineColor: '#4b708c', secondaryColor: '#fff4d8', tertiaryColor: '#f1f6fa' }, flowchart: { htmlLabels: false, useMaxWidth: false, curve: 'linear', nodeSpacing: 28, rankSpacing: 42 } }))

  // 顺序渲染可定位具体错误图，避免一张错误遮蔽其他源的位置。
  for (const filename of documents) {
    // 经 read 准备 source，供后续状态判断或输出复用
    const source = read(filename)
    // 经 Marked 准备 lexer，供后续状态判断或输出复用
    const lexer = new Marked()
    // 经 lexer.lexer 准备 tokens，供后续状态判断或输出复用
    const tokens = lexer.lexer(source)
    // 通过 lexer.walkTokens 完成 render 此阶段的边界操作
    lexer.walkTokens(tokens, token => { if (token.type === 'link' || token.type === 'image') validateLink(token.href, filename) })
    // 经 tokens.filter 准备 diagramTokens，供后续状态判断或输出复用
    const diagramTokens = tokens.filter(token => token.type === 'code' && token.lang === 'mermaid')
    // 固定 rendered 的成员与顺序，使后续处理有明确输入范围
    const rendered = []
    // 逐项处理 diagramTokens、entries，限定本轮处理的输入范围
    for (const [index, token] of diagramTokens.entries()) {
      // 保存 id 的阶段状态，供 render 后续判断与输出使用
      const id = filename.slice(0, 2) + '-' + String(index + 1).padStart(2, '0')
      // 经 source.slice 准备 before，供后续状态判断或输出复用
      const before = source.slice(0, source.indexOf(token.raw))
      // 固定 headings 的成员与顺序，使后续处理有明确输入范围
      const headings = [...before.matchAll(/^#{2,3} (.+)$/gm)]
      // 保存 title 的阶段状态，供 render 后续判断与输出使用
      const title = headings.at(-1)?.[1] || id
      // 经 page.evaluate(async ({ id, text }) => { // Mermaid 自身解… 准备 result，供后续状态判断或输出复用
      const result = await page.evaluate(async ({ id, text }) => {
        // Mermaid 自身解析并排版；不以正则或占位图片代替渲染校验。
        const { svg } = await mermaid.render('diagram-' + id, text)
        // 保存 element 的阶段状态，供 render 后续判断与输出使用
        const element = new DOMParser().parseFromString(svg, 'image/svg+xml').documentElement
        // 经 element.getAttribute('viewBox').split(/\s+/).map 准备 box，供后续状态判断或输出复用
        const box = element.getAttribute('viewBox').split(/\s+/).map(Number)
        // 将 svg、width、box、height 交还调用方，结束本次处理路径
        return { svg, width: box[2], height: box[3] }
      }, { id, text: token.text }).catch(error => { throw new Error(filename + ' / diagram ' + (index + 1) + ': ' + error.message) })
      // 根据 result、width、height 区分处理路径，只推进当前适用的逻辑
      if (!(result.width > 0 && result.height > 0)) throw new Error('Empty diagram: ' + id)
      // 保存 svgName 的阶段状态，供 render 后续判断与输出使用
      const svgName = 'svg/' + id + '.svg'
      // 通过 output 完成 render 此阶段的边界操作
      output(svgName, result.svg + '\n')
      // 经 diagrams.push 累积本轮成员，让后续处理使用完整列表
      diagrams.push({ id, source: filename, title, svg: svgName, width: result.width, height: result.height })
      // 经 rendered.push 累积本轮成员，让后续处理使用完整列表
      rendered.push({ ...result, svgName, id, title, text: token.text })
    }
    // Markdown 标题有稳定锚点，每篇保留完整说明/参数/证据并配图。
    let diagramIndex = 0
    // 固定 headings 的成员与顺序，使后续处理有明确输入范围
    const headings = []
    // 经 Map 准备 headingCounts，供后续状态判断或输出复用
    const headingCounts = new Map()
    // 固定 renderer 的成员与顺序，使后续处理有明确输入范围
    const renderer = {
      // 定义方法 heading，由调用方按声明参数触发
      heading(token) {
        // 经 token.text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu… 准备 base，供后续状态判断或输出复用
        const base = token.text.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s+/g, '-')
        // 保存 count 的阶段状态，供 render 后续判断与输出使用
        const count = headingCounts.get(base) || 0
        // 通过 headingCounts.set 完成 render 此阶段的边界操作
        headingCounts.set(base, count + 1)
        // 保存 id 的阶段状态，供 render 后续判断与输出使用
        const id = base + (count ? '-' + count : '')
        // 根据 token、depth 区分处理路径，只推进当前适用的逻辑
        if (token.depth === 2) headings.push({ id, text: token.text })
        // 将 token、depth、escape、id、parser 交还调用方，结束本次处理路径
        return '<h' + token.depth + ' id="' + escape(id) + '">' + this.parser.parseInline(token.tokens) + '</h' + token.depth + '>'
      },
      // 定义方法 link，由调用方按声明参数触发
      link(token) { return '<a href="' + escape(webLink(token.href)) + '">' + this.parser.parseInline(token.tokens) + '</a>' },
      // 定义方法 code，由调用方按声明参数触发
      code(token) {
        // 根据 token、lang 区分处理路径，只推进当前适用的逻辑
        if (token.lang !== 'mermaid') return '<pre><code>' + escape(token.text) + '</code></pre>'
        // 保存 item 的阶段状态，供 render 后续判断与输出使用
        const item = rendered[diagramIndex++]
        // 将 item、id、svgName、escape、title 交还调用方，结束本次处理路径
        return '<figure class="diagram" id="figure-' + item.id + '"><div class="tools"><strong>图 ' + item.id + '</strong><button data-zoom="out">− 缩小</button><button data-zoom="fit">适应宽度</button><button data-zoom="reset">100%</button><button data-zoom="in">＋ 放大</button><a href="' + item.svgName + '">打开 SVG ↗</a></div><div class="diagram-scroll"><img loading="lazy" src="' + item.svgName + '" alt="' + escape(item.title) + '" data-width="' + item.width + '" style="width:' + item.width + 'px"></div><details><summary>Mermaid 源图</summary><pre><code>' + escape(item.text) + '</code></pre></details></figure>'
      },
    }
    // 经 new Marked({ gfm: true, renderer }).parse(source).repl… 准备 body，供后续状态判断或输出复用
    const body = new Marked({ gfm: true, renderer }).parse(source).replaceAll('<table>', '<div class="table-scroll"><table>').replaceAll('</table>', '</table></div>')
    // 经 pages.push 累积本轮成员，让后续处理使用完整列表
    pages.push({ filename, body, headings, count: rendered.length, title: /^# (.+)$/m.exec(source)?.[1] || filename })
    // 通过 process.stdout.write 输出此处的诊断或检查结果
    process.stdout.write(filename + ': ' + rendered.length + ' diagrams rendered\n')
  }
// 无论受保护步骤成功或失败，均在此完成最终收尾
} finally {
  // 任何解析失败也关闭临时浏览器，避免遗留 headless 进程。
  await browser.close()
}

// 共享静态资源只服务本图册，不触碰原有 docs 网站构建链。
output('assets/atlas.css', css)
// 通过 output 完成 render 此阶段的边界操作
output('assets/atlas.js', js)
// 逐项处理 pages，限定本轮处理的输入范围
for (const page of pages) {
  // 经 pages.map(item => '<a' + (item === page ? ' class="act… 准备 navigation，供后续状态判断或输出复用
  const navigation = pages.map(item => '<a' + (item === page ? ' class="active"' : '') + ' href="' + webLink(item.filename) + '">' + escape(item.filename === 'README.md' ? '图册总目录' : item.filename.replace('.md', '')) + '</a>').join('')
  // 经 page.headings.map(item => '<a class="section" href="#'… 准备 toc，供后续状态判断或输出复用
  const toc = page.headings.map(item => '<a class="section" href="#' + escape(item.id) + '">' + escape(item.text) + '</a>').join('')
  // 保存 html 的阶段状态，供 render 后续判断与输出使用
  const html = '<!doctype html>\n<html lang="zh-CN"><head><meta charset="UTF-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>' + escape(page.title) + ' · Bustoken</title><link rel="stylesheet" href="assets/atlas.css"><script src="assets/atlas.js" defer></script></head><body><header><a href="index.html"><strong>BUSTOKEN · 项目逻辑流程图册</strong></a><p>' + escape(reviewedOn) + ' · 后端 app 目录 Git 树 ' + baseline.slice(0, 12) + ' · ' + diagrams.length + ' 幅矢量图 · 离线可读</p></header><div class="layout"><aside><nav>' + navigation + toc + '</nav></aside><main>' + page.body + '<footer>后端 app 目录 Git 树 ' + baseline + '。静态源码核对；业务与部署测试结果另行记录。<br><a href="' + escape(page.filename) + '">本页 Markdown 源文档</a> · <a href="manifest.json">图形与文件校验清单</a></footer></main></div></body></html>\n'
  // 通过 output 完成 render 此阶段的边界操作
  output(webLink(page.filename), html)
}

// 摘要清单使 --check 能检测源文档、渲染工具和交付物的漂移。
persist('manifest.json', JSON.stringify({ baseline, dependencies: dependencyInputs, reviewedOn, rendererSha256: digest(read('render.mjs')), inputs, outputs, diagrams }, null, 2) + '\n')
// 通过 process.stdout.write 输出此处的诊断或检查结果
process.stdout.write('Built ' + diagrams.length + ' SVG diagrams and ' + pages.length + ' offline HTML pages.\n')
