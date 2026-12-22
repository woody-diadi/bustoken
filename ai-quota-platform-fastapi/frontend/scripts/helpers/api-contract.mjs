/** Inspect actual request expressions, including conditional URLs and lookup endpoint maps. */
import { babelParse } from '@vue/compiler-sfc'

// 定义 walk 的前端行为与交互边界。
function walk(node, visit) {
  // Ignore primitive metadata while visiting every nested syntax node, including conditional branches.
  if (!node || typeof node !== 'object') return
  // 根据当前状态选择对应的界面或交互分支。
  if (node.type) visit(node)
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const value of Object.values(node)) {
    // 根据当前状态选择对应的界面或交互分支。
    if (Array.isArray(value)) value.forEach(child => walk(child, visit))
    // 根据当前状态选择对应的界面或交互分支。
    else if (value && typeof value === 'object') walk(value, visit)
  }
}

// 定义 requestCalls 的前端行为与交互边界。
export function requestCalls(source, filename) {
  // Resolve imported client aliases so renaming request cannot bypass contract checks.
  const ast = babelParse(source, { sourceType: 'module' })
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const clients = new Set(ast.program.body
    .filter(node => node.type === 'ImportDeclaration' && /\/utils\/request(?:\.js)?$/.test(node.source.value))
    .flatMap(node => node.specifiers.map(specifier => specifier.local.name)))
  // Keep static endpoint maps available when lookup APIs select an endpoint by resource type.
  const maps = new Map()
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const statement of ast.program.body) {
    // 根据当前状态选择对应的界面或交互分支。
    if (statement.type !== 'VariableDeclaration' || statement.kind !== 'const') continue
    // 遍历当前集合，逐项更新页面状态或输出。
    for (const declaration of statement.declarations) {
      // 根据当前状态选择对应的界面或交互分支。
      if (declaration.id.type === 'Identifier' && declaration.init?.type === 'ObjectExpression') {
        // 通过 maps.set 完成 api-contract 此阶段的边界操作
        maps.set(declaration.id.name, declaration.init)
      }
    }
  }
  // 定义 paths 的前端行为与交互边界。
  function paths(node) {
    // Literal segments remain exact; interpolated identifiers share OpenAPI's parameter placeholder.
    if (node?.type === 'StringLiteral') return [node.value]
    // 根据当前状态选择对应的界面或交互分支。
    if (node?.type === 'TemplateLiteral') return [node.quasis.map(part => part.value.cooked).join('{}')]
    // Both possible URLs must be checked even though only one is selected at runtime.
    if (node?.type === 'ConditionalExpression') return [...paths(node.consequent), ...paths(node.alternate)]
    // 根据当前状态选择对应的界面或交互分支。
    if (node?.type === 'MemberExpression' && maps.has(node.object.name)) {
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const properties = maps.get(node.object.name).properties
      // Spreads or methods may conceal endpoints; reject maps that cannot be exhaustively inspected.
      if (properties.some(property => property.type !== 'ObjectProperty')) throw new Error(`${filename}: unsupported endpoint map`)
      // 根据当前状态选择对应的界面或交互分支。
      if (node.computed && node.property.type !== 'StringLiteral') return properties.flatMap(property => paths(property.value))
      // A fixed property selects one endpoint; a dynamic property above checks the complete map.
      const key = node.computed ? node.property.value : node.property.name
      // 初始化或更新当前状态，供后续渲染和交互使用。
      const property = properties.find(property => (property.key.name ?? property.key.value) === key)
      // 结束当前分支并向调用方传递结果或错误。
      return paths(property?.value)
    }
    // Unsupported expressions are gate failures, never silently skipped calls.
    throw new Error(`${filename}:${node?.loc?.start.line ?? '?'}: unverified request URL (${node?.type})`)
  }
  // Inspect only the imported HTTP client; unrelated method calls and comments are not requests.
  const calls = []
  // 通过 walk 完成 api-contract 此阶段的边界操作
  walk(ast.program, node => {
    // 根据当前状态选择对应的界面或交互分支。
    if (node.type !== 'CallExpression') return
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const callee = node.callee
    // Configuration-object calls need explicit parsing before they can be considered verified.
    if (callee.type === 'Identifier' && clients.has(callee.name)) throw new Error(`${filename}: unverified request config call`)
    // 根据当前状态选择对应的界面或交互分支。
    if (callee.type !== 'MemberExpression' || !clients.has(callee.object.name)) return
    // Require a known HTTP verb instead of guessing a dynamic dispatch method.
    const method = callee.computed ? callee.property.value : callee.property.name
    // 根据当前状态选择对应的界面或交互分支。
    if (!['get', 'post', 'put', 'patch', 'delete', 'head', 'options'].includes(method)) {
      // 结束当前分支并向调用方传递结果或错误。
      throw new Error(`${filename}:${node.loc.start.line}: unverified request method ${method}`)
    }
    // Preserve call locations so contract failures can identify the source of each expanded URL.
    for (const path of paths(node.arguments[0])) calls.push({ method: method.toUpperCase(), path, line: node.loc.start.line })
  })
  // 结束当前分支并向调用方传递结果或错误。
  return calls
}
