# 自愿 2FA 与登录保护

**简体中文** | [English](authentication-protection.en.md)

适用版本为 bustoken 1.12.10。实际启用状态取决于部署配置。

## 绑定与登录

所有角色均自愿绑定，包括平台管理员和企业主。当前用户尚未绑定时，管理布局显示推荐提示，不阻断登录或导航。用户管理显示是否已绑定，不呈现按角色强制绑定要求。

在账户 2FA 设置中验证当前密码，扫描认证器二维码（或手工输入密钥），在十分钟内输入六位验证码确认。setup 响应带 `Cache-Control: no-store`。二维码及手工密钥均为凭据，不得写入支持记录。启用成功会撤销既有会话，需要重新登录。自助解绑须提供当前密码和未使用的认证器验证码，同样撤销会话。

| 接口 | 输入与结果 |
| --- | --- |
| `GET /api/v1/auth/2fa/status` | 已登录用户的 `enabled` 状态 |
| `POST /api/v1/auth/2fa/setup` | `password`；返回临时绑定材料 |
| `POST /api/v1/auth/2fa/enable` | 六位数字字符串 `code`；`enabled=true`、`login_required=true` |
| `POST /api/v1/auth/2fa/disable` | `password`、`code`；`enabled=false`、`login_required=true` |
| `POST /api/v1/auth/2fa/verify` | 公开挑战兑换，输入 `challenge_token`、`code` |
| `POST /api/v1/users/{user_id}/2fa/reset` | 有权限管理员本人的 `password`；清除目标绑定并撤销目标会话 |

已绑定账号通过密码检查后返回 `two_factor_required=true`、`challenge_token`、`expires_in=300`。只有成功兑换才返回 `token`、`refresh_token`、`user`。挑战仅可用一次，绑定账号认证版本及密码指纹，不能访问管理 API。兑换时重新检查账号及 IP 准入。SSO 在账号已绑定时按供应商的 `require_two_factor` 策略决定二次验证；自愿绑定不覆盖该策略。

平台管理员可重置绑定；企业主可重置同企业下级账号，部门管理员可重置同企业、同部门员工。以后端检查为准，包括非平台管理员不得自重置的限制。认证器遗失时须由有权限的管理员重置，此流程不提供恢复码。setup、enable、disable、reset 均记录审计事件。

## 失败窗口与恢复

共享认证保护覆盖密码登录失败、已验证挑战兑换时 OTP 无效，以及已登录改密时旧密码错误。原有每分钟登录/OTP 限流和数据库账号/TOTP 锁定仍适用。TOTP 校验五次失败锁定 30 分钟。绑定和管理员重置的密码检查保留原数据库保护，不是共享保护模块的额外调用入口。

| 配置 | 默认值 | 观察范围 |
| --- | --- | --- |
| `AUTH_FAILURE_IP_LIMIT` | 20 | 精确 IP 在滚动一小时内的失败次数 |
| `AUTH_FAILURE_IP_ACCOUNT_LIMIT` | 8 | 精确 IP 在滚动一小时内尝试的不同账号数 |
| `AUTH_FAILURE_NETWORK_LIMIT` | 100 | IPv4 /24 或 IPv6 /64 在滚动一小时内的失败次数 |
| `AUTH_FAILURE_NETWORK_ACCOUNT_LIMIT` | 40 | 同网段在滚动一小时内尝试的不同账号数 |
| `AUTH_FAILURE_ACCOUNT_LIMIT` | 10 | 真实用户在滚动一天内的失败次数 |
| `AUTH_COOLDOWN_BASE_SECONDS` | 60 | 初始冷却秒数 |
| `AUTH_COOLDOWN_MAX_SECONDS` | 1800 | 默认最长冷却，可配置到 86400 秒 |

冷却结束后继续失败可使延迟翻倍，直至配置上限；升级历史保留一天。成功登录不清空滚动历史，冷却中的请求也不延长冷却到期时间。IPv4 映射 IPv6 与对应 IPv4 共用来源桶。不存在的用户名计入来源/网段检测，不创建账号级一天窗口键。

HTTP 429 / `AUTH_LOGIN_THROTTLED` 带一致的 `Retry-After` 与 `data.retry_after` 秒数及 `Cache-Control: no-store`；即使凭据正确也应等待后再尝试。响应不透露触发哪个阈值。Redis 保存经 HMAC 派生的来源/账号标识，不保存密码、OTP、挑战令牌或明文来源/账号标识。Redis 提供跨 worker 权威状态；服务不可用时采用有界进程本地保护，不能视为全局分布式限额。Redis 连接池饱和则返回 503 / `REDIS_POOL_BUSY` 和 `Retry-After: 1`。

通过 UserService 将启用用户改为停用时，同一事务递增 `auth_version`。既有访问/刷新令牌、OTP 挑战和 SSO 票据在重新启用账号后仍无效；替换密码也递增认证版本。这是停用账号的行为，与解绑 TOTP 分开。

## 存储与证据

本次不新增 SQL 迁移：加密 TOTP/待绑定密钥、绑定到期、重放时间步、失败/锁定状态及 `auth_version` 已存在于当前 full schema。一次性挑战使用令牌黑名单，共享防滥用窗口保存在 Redis。当前安装不得重放历史 1.12.1 SQL。

源码：[共享保护](../../app/core/auth_throttle.py)、[配置](../../app/core/config.py)、[认证路由](../../app/domains/platform/api/auth.py)、[TOTP 路由](../../app/domains/platform/api/two_factor.py)、[TOTP 服务](../../app/domains/platform/services/two_factor_service.py)、[用户服务](../../app/domains/platform/services/user_service.py)、[推荐提示](../../frontend/src/components/TwoFactorRecommendation.vue)。回归源码：[单元测试](../../test/unit/test_auth_throttle.py)、[Redis 集成测试](../../test/integration/test_auth_throttle_redis.py)、[安全回归](../../test/unit/test_review_security_regressions.py)。这些链接说明覆盖范围，不代表本次文档修改重新执行了生产或真实 IdP 验收。
