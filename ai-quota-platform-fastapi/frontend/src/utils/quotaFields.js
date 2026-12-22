/** Render only observed fields; absence never becomes a calculated quota value. */
export function reportedQuotaFields(window) {
  const attributes = window?.attributes
  if (attributes?.data_origin !== 'upstream') return []
  return Object.keys(attributes)
    .filter(key => key.startsWith('reported_'))
    .map(key => {
      const field = key.slice('reported_'.length)
      return {
        field,
        label: attributes[`label_${field}`] || field,
        value: attributes[key],
        unit: attributes[`display_unit_${field}`] || ''
      }
    })
}

/** Preserve zero and false; missing or explicit null is presented as unreported. */
export function reportedText(value, missing = '—') {
  // 将 value、missing、JSON、stringify、String 交还调用方，结束本次处理路径
  return value == null ? missing : typeof value === 'object' ? JSON.stringify(value) : String(value)
}
