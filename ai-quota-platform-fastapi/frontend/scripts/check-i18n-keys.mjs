/** 检查源码引用的翻译键与中英文 locale 注册、结构的一致性。 */
import fs from 'node:fs'
// 复用 node:path 的正式接口，避免在本模块复制其实现
import path from 'node:path'
// 复用 node:url 的正式接口，避免在本模块复制其实现
import { fileURLToPath } from 'node:url'

// 初始化或更新当前状态，供后续渲染和交互使用。
const frontendRoot = fileURLToPath(new URL('../', import.meta.url))
// 初始化或更新当前状态，供后续渲染和交互使用。
const sourceRoot = path.join(frontendRoot, 'src')
// 初始化或更新当前状态，供后续渲染和交互使用。
const localeRoot = path.join(sourceRoot, 'locales')
// 初始化或更新当前状态，供后续渲染和交互使用。
const languages = ['zh-CN', 'en']
// 初始化或更新当前状态，供后续渲染和交互使用。
const sourceExtensions = new Set(['.js', '.ts', '.vue'])

/** 递归收集目录下的源码文件。 */
function walkFiles(directory) {
  // 结束当前分支并向调用方传递结果或错误。
  return fs.readdirSync(directory, { withFileTypes: true }).flatMap(entry => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const entryPath = path.join(directory, entry.name)
    // 结束当前分支并向调用方传递结果或错误。
    return entry.isDirectory() ? walkFiles(entryPath) : [entryPath]
  })
}

/** 将 locale 对象递归展开为点号分隔的键集合。 */
function flattenKeys(value, prefix = '', keys = new Set()) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!value || typeof value !== 'object' || Array.isArray(value)) return keys
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const [name, child] of Object.entries(value)) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const key = prefix ? `${prefix}.${name}` : name
    // 通过 keys.add 完成 check-i18n-keys 此阶段的边界操作
    keys.add(key)
    // 通过 flattenKeys 完成 check-i18n-keys 此阶段的边界操作
    flattenKeys(child, key, keys)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return keys
}

/** 读取指定语言目录中的 JSON locale 并汇总其键集合。 */
function loadLocale(language) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const directory = path.join(localeRoot, language)
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const keys = new Set()
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const file of walkFiles(directory).filter(file => path.extname(file) === '.json')) {
    // 通过 flattenKeys 完成 check-i18n-keys 此阶段的边界操作
    flattenKeys(JSON.parse(fs.readFileSync(file, 'utf8')), '', keys)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return keys
}

/** 检查语言入口是否注册了该语言目录中的全部 locale 模块。 */
function checkLocaleRegistration(language, errors) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const indexSource = fs.readFileSync(path.join(localeRoot, language, 'index.ts'), 'utf8')
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const exportBody = indexSource.slice(indexSource.indexOf('export default'))
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const importPattern = /^import\s+(\w+)\s+from\s+['"]\.\/[^'"]+\.json['"]/gm
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const match of indexSource.matchAll(importPattern)) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!exportBody.includes(`...${match[1]}`)) {
      // 经 errors.push 累积本轮成员，让后续处理使用完整列表
      errors.push(`${language}: locale module ${match[1]} is imported but not registered`)
    }
  }
}

/** 扫描源码中的翻译调用，建立键到引用文件的索引。 */
function collectReferences() {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const references = new Map()
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const translationCallPattern = /(?:^|[^\w$])(?:t|\$t)\(\s*(['"])([^'"]+)\1/g
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const conditionalCallPattern = /(?:^|[^\w$])(?:t|\$t)\([^\n)]*\?\s*(['"])([^'"]+)\1\s*:\s*(['"])([^'"]+)\3/g
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const templateCallPattern = /(?:^|[^\w$])(?:t|\$t)\(\s*`([^`$]+)(?:\$\{|`)/g
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const indirectKeyPattern = /(?:label|labelKey|titleKey|label_key|title_key)\s*:\s*(['"])([A-Za-z]\w*(?:\.\w+)+)\1/g

  /** 将一个规范化翻译键记录到引用文件集合。 */
  function addReference(key, relativeFile) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const normalizedKey = key.endsWith('.') ? key.slice(0, -1) : key
    // 根据当前状态选择对应的界面或交互分支。
    if (!references.has(normalizedKey)) references.set(normalizedKey, new Set())
    // 通过 references.get(normalizedKey).add 完成 check-i18n-keys 此阶段的边界操作
    references.get(normalizedKey).add(relativeFile)
  }

  // 遍历当前集合，逐项更新页面状态或输出。
  for (const file of walkFiles(sourceRoot).filter(file => sourceExtensions.has(path.extname(file)))) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const source = fs.readFileSync(file, 'utf8')
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const relativeFile = path.relative(sourceRoot, file)
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const pattern of [translationCallPattern, indirectKeyPattern]) {
      // 遍历当前集合，逐项更新页面状态或输出。
      for (const match of source.matchAll(pattern)) {
        // 通过 addReference 完成 check-i18n-keys 此阶段的边界操作
        addReference(match[2], relativeFile)
      }
    }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const match of source.matchAll(conditionalCallPattern)) {
      // 通过 addReference 完成 check-i18n-keys 此阶段的边界操作
      addReference(match[2], relativeFile)
      // 通过 addReference 完成 check-i18n-keys 此阶段的边界操作
      addReference(match[4], relativeFile)
    }
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const match of source.matchAll(templateCallPattern)) addReference(match[1], relativeFile)
  }
  // 结束当前分支并向调用方传递结果或错误。
  return references
}

// 初始化或更新当前状态，供后续渲染和交互使用。
const localeKeys = Object.fromEntries(languages.map(language => [language, loadLocale(language)]))
// 初始化或更新当前状态，供后续渲染和交互使用。
const references = collectReferences()
// 初始化或更新当前状态，供后续渲染和交互使用。
const errors = []

// 遍历当前集合，逐项更新页面状态或输出。
for (const language of languages) checkLocaleRegistration(language, errors)

// 遍历当前集合，逐项更新页面状态或输出。
for (const [key, files] of references) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const language of languages) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!localeKeys[language].has(key)) {
      // 经 errors.push 累积本轮成员，让后续处理使用完整列表
      errors.push(`${language}: missing ${key} (used by ${[...files].join(', ')})`)
    }
  }
}

// 遍历当前集合，逐项更新页面状态或输出。
for (const language of languages) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const otherLanguage = languages.find(value => value !== language)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const key of localeKeys[language]) {
    // 根据当前状态选择对应的界面或交互分支。
    if (!localeKeys[otherLanguage].has(key)) {
      // 经 errors.push 累积本轮成员，让后续处理使用完整列表
      errors.push(`${otherLanguage}: missing ${key} (present in ${language})`)
    }
  }
}

// 根据当前状态选择对应的界面或交互分支。
if (errors.length) {
  // 结束当前分支并向调用方传递结果或错误。
  throw new Error(`i18n validation failed:\n${[...new Set(errors)].sort().join('\n')}`)
}

// 通过 console.log 输出此处的诊断或检查结果
console.log(`i18n key check passed (${localeKeys['zh-CN'].size} keys, ${references.size} references)`)
