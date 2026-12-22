#!/usr/bin/env bash
# Historical relocation/rollback repair is not part of current-release deployment.
set -euo pipefail
# 按显式语言参数选择说明；此退役入口只返回指导和退出状态。
if [[ " ${*} " == *" --lang en "* ]]; then
  # 把英文退役说明交给标准错误，使脚本调用方仍能区分正常输出与诊断。
  printf '%s\n' 'Legacy layout repair is retired. Use deploy.sh for supported normal upgrades. A separately authorized one-time beta reset uses reset-beta.sh; it is not recovery for a failed upgrade.' >&2
# 未显式选择英文时使用默认中文说明，保持同一退出语义。
else
  # 提示受支持的入口，同时明确独立重置不能承担升级失败恢复。
  printf '%s\n' '旧布局兼容修复入口已退役。受支持的正常升级使用 deploy.sh；单独授权的一次性内测重置使用 reset-beta.sh，不能用作升级失败恢复。' >&2
fi
# 帮助请求只展示说明并成功结束，其他调用仍按退役入口拒绝执行。
if [[ " ${*} " == *" --help "* || " ${*} " == *" -h "* ]]; then
  # 向帮助调用者报告正常完成，便于脚本化检查入口说明。
  exit 0
fi
# 用非零状态拒绝实际修复请求，避免操作者误以为已执行恢复。
exit 2
