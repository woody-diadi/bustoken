"""Removed catalog arithmetic and child-price endpoints cannot be used accidentally."""

# 从真实 FastAPI 路由注册生成契约，防止旧接口仍可绕过统一入口。
from fastapi import FastAPI

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import pricing_api, rate_api


def test_only_unified_original_price_and_supplier_calendar_apis_are_exposed():
    """OpenAPI contains the new atomic import and no old price/modifier writes."""
    # Use the actual router registry, not source-text matching.
    app = FastAPI()
    # 调用 app.include_router 完成 test_only_unified_original_price_and_supplier_calendar_apis_are_exposed 此阶段的边界操作
    app.include_router(rate_api.router)
    # 调用 app.include_router 完成 test_only_unified_original_price_and_supplier_calendar_apis_are_exposed 此阶段的边界操作
    app.include_router(pricing_api.router)
    # 为 only_unified_original_price_and_supplier_calendar_apis_are_exposed 准备 paths 场景数据
    paths = app.openapi()["paths"]
    # 新导入必须存在，旧目录试算和供应商单价/峰谷子资源必须消失。
    assert "/api/v1/quota-eq-rate-catalogs/import" in paths
    # 核对 paths 满足 only_unified_original_price_and_supplier_calendar_apis_are_exposed 的预期契约
    assert "/api/v1/quota-eq-rate-catalogs/{catalog_id}/simulate" not in paths
    # 核对 any、path、paths 满足 only_unified_original_price_and_supplier_calendar_apis_are_exposed 的预期契约
    assert not any("time-modifiers" in path or "rate-lines" in path for path in paths)
