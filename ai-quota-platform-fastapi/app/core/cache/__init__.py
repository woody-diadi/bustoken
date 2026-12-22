"""
缓存模块 - 提供应用层缓存管理功能.

该模块包含各种缓存实现,用于提升系统性能和减少数据库查询压力.
主要包括 IP 白名单缓存等功能,支持 Redis 缓存和内存降级策略.

使用方式:
    from app.core.cache.ip_whitelist_cache import get_cached_whitelist
"""
