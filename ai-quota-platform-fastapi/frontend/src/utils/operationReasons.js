/** Apply the selected reason's note policy without retaining forbidden text. */
export function setReasonPolicy(form, item) {
  // 同步 form.notePolicy 的阶段状态，使后续读取反映本次处理结果
  form.notePolicy = item?.note_policy || 'optional'
  // 根据当前状态选择对应的界面或交互分支。
  if (form.notePolicy === 'forbidden') form.note = ''
}

/** Build an operation payload; callers supply current translations and the notice channel. */
export function operationReasonPayload(form, { reasonRequired, noteRequired, warn }) {
  // 根据当前状态选择对应的界面或交互分支。
  if (!form.operationReasonCode) {
    // 通过 warn 完成 operationReasons 此阶段的边界操作
    warn(reasonRequired)
    // 结束当前分支并向调用方传递结果或错误。
    return null
  }
  // 初始化或更新当前状态，供后续渲染和交互使用。
  const note = String(form.note || '').trim()
  // 根据当前状态选择对应的界面或交互分支。
  if (form.notePolicy === 'required' && !note) {
    // 通过 warn 完成 operationReasons 此阶段的边界操作
    warn(noteRequired)
    // 结束当前分支并向调用方传递结果或错误。
    return null
  }
  // 结束当前分支并向调用方传递结果或错误。
  return {
    operation_reason_code: form.operationReasonCode,
    ...(note && form.notePolicy !== 'forbidden' ? { note } : {})
  }
}
