/** Normalize model metadata to the same shape as remote select options. */
export function collectionOption(item) {
  // 结束当前分支并向调用方传递结果或错误。
  return { ...item, value: item.id ?? item.value, label: item.label || item.display_name || item.code }
}

/** Store options in the caller's component/scope-owned Map. */
export function cacheOptions(cache, items, normalize = item => item) {
  // 遍历当前集合，逐项更新页面状态或输出。
  for (const item of items) {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const option = normalize(item)
    // 通过 cache.set 完成 optionCache 此阶段的边界操作
    cache.set(String(option.value), option)
  }
}

/** Cache a query's options while preserving its response and pagination metadata. */
export function cachedOptionLoader(loader, cache, normalize) {
  // 结束当前分支并向调用方传递结果或错误。
  return async params => {
    // 初始化或更新当前状态，供后续渲染和交互使用。
    const result = await loader(params)
    // 通过 cacheOptions 完成 optionCache 此阶段的边界操作
    cacheOptions(cache, result.items, normalize)
    // 结束当前分支并向调用方传递结果或错误。
    return result
  }
}

/** Return a selected option for remote-select label echo, or an empty list. */
export function optionFor(cache, value) {
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const option = cache.get(String(value))
  // 结束当前分支并向调用方传递结果或错误。
  return option ? [option] : []
}

/** Resolve a label with a caller-localized missing-value fallback. */
export function optionLabel(cache, value, fallback) {
  // 结束当前分支并向调用方传递结果或错误。
  return cache.get(String(value))?.label || fallback
}
