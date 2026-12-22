"""可重建 Redis 缓存格式；部署工具以 AST 读取，不导入应用配置。"""

# 缓存格式与 MySQL 迁移共用发布号：仅变更受影响族为对应 1.12.X，未变族保持原值。
# 部署工具直接读取字面量；不包含认证、限流及租约状态，也不自动清除旧键。
REDIS_CACHE_VERSIONS = {
    "provider_error_mapping": "1.12.6",
    "ip_whitelist": "1.12.6",
    "branding": "1.12.6",
    "supply_snapshot": "1.12.6",
}
