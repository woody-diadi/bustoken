"""Joint publication binds confirmations and keeps one transaction boundary."""

# These isolated tests never connect to a database or upstream service.
from datetime import UTC, datetime

# 装配 SimpleNamespace 依赖，使 test_pricing_publication 使用标准接口完成其职责
from types import SimpleNamespace

# 装配 AsyncMock 依赖，使 test_pricing_publication 使用标准接口完成其职责
from unittest.mock import AsyncMock

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import FastAPI

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 装配 pytest 依赖，使 test_pricing_publication 使用标准接口完成其职责
import pytest

# 复用真实实现 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用真实实现 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import pricing_api

# 复用真实实现 app.domains.accounting，避免在本模块复制其规则
from app.domains.accounting import pricing_publication as publication

# 复用真实实现 app.domains.api_support，避免在本模块复制其规则
from app.domains.api_support import ApiBoundaryError


# 验证 selection_rejects_empty_or_incomplete_scope 场景，使用独立测试输入和断言
@pytest.mark.parametrize("payload", [{}, {"rule_id": 1}, {"catalog_id": 1, "provider_account_id": 2}])
def test_selection_rejects_empty_or_incomplete_scope(payload):
    # No-op requests and ambiguous account/rule scope fail before any persistence access.
    with pytest.raises(ValidationError):
        # 调用 publication.PublicationSelection.model_validate 完成 test_selection_rejects_empty_or_incomplete_scope 此阶段的边界…
        publication.PublicationSelection.model_validate(payload)


# 验证 catalog_only_does_not_require_supplier 场景，使用独立测试输入和断言
def test_catalog_only_does_not_require_supplier():
    # Enterprise original prices remain editable before any supplier has been configured.
    selected = publication.PublicationSelection(catalog_id=2)
    # 核对 selected.provider_id 满足 catalog_only_does_not_require_supplier 的预期契约
    assert selected.provider_id is None


# 定义异步函数 coordinator，接收 monkeypatch
@pytest.fixture
async def coordinator(monkeypatch):
    # Fake current reads expose realistic row mutation without opening existing databases.
    session = SimpleNamespace(get=AsyncMock(), scalar=AsyncMock(), execute=AsyncMock(), flush=AsyncMock())
    # 为 coordinator 准备 service 场景数据
    service = publication.PricingPublicationService(session)
    # 为 coordinator 准备 catalog 场景数据
    catalog = SimpleNamespace(id=10, status="draft", version=1)
    # 为 coordinator 准备 rule 场景数据
    rule = SimpleNamespace(
        id=20,
        status="draft",
        version=1,
        provider_id=3,
        provider_account_id=None,
        scope_type="provider_default",
        pricing_mode="payg",
    )
    # 为 coordinator 准备 session.get.return_value 场景数据
    session.get.return_value = SimpleNamespace(enterprise_id=5)
    # 为 coordinator 准备 session.scalar.return_value 场景数据
    session.scalar.return_value = rule
    # 为 coordinator 准备 baseline 场景数据
    baseline = SimpleNamespace(id=19, status="published", version=1)
    # 为 coordinator 准备 session.execute.return_value 场景数据
    session.execute.return_value = SimpleNamespace(scalars=lambda: SimpleNamespace(all=lambda: [baseline]))
    # 为 coordinator 准备 service.prices.catalog 场景数据
    service.prices.catalog = AsyncMock(return_value=catalog)
    # 为 coordinator 准备 service.prices.current 场景数据
    service.prices.current = AsyncMock(return_value=SimpleNamespace(id=9, status="published", version=1))
    # 为 coordinator 准备 prices 场景数据
    prices = [{"usage_dimension": "input_tokens", "price_amount": "2", "unit_size": "1000000"}]
    # 为 coordinator 准备 service.prices.rates 场景数据
    service.prices.rates = AsyncMock(return_value=prices)
    # 为 coordinator 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(publication, "price_payload", lambda value: dict(value))
    # 为 coordinator 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(publication, "_public", lambda value: dict(vars(value)) if value else None)
    # 为 coordinator 准备 at 场景数据
    at = datetime(2026, 10, 20, tzinfo=UTC)
    # 为 coordinator 准备 gate 场景数据
    gate = AsyncMock(return_value=at)
    # 为 coordinator 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(publication, "lock_pricing_configuration", gate)
    # 为 coordinator 准备 service.prices.publish 场景数据
    service.prices.publish = AsyncMock(return_value=catalog)
    # 为 coordinator 准备 service.rules.publish 场景数据
    service.rules.publish = AsyncMock(return_value=rule)
    # 为 coordinator 准备 selected 场景数据
    selected = publication.PublicationSelection(provider_id=3, catalog_id=10, rule_id=20)
    # 将 service、selected、catalog、rule、prices 交还调用方，作为 coordinator 的处理结果
    return service, selected, catalog, rule, prices, gate, at, baseline


# 验证 joint_publication_reuses_one_gate_and_exact_cutover 场景，使用独立测试输入和断言
async def test_joint_publication_reuses_one_gate_and_exact_cutover(coordinator):
    # 为 joint_publication_reuses_one_gate_and_exact_cutover 准备 (service, selected, catalog, rule, _, gate, at, _) 场景数据
    service, selected, catalog, rule, _, gate, at, _ = coordinator
    # 为 joint_publication_reuses_one_gate_and_exact_cutover 准备 preview 场景数据
    preview = await service.preview(5, 7, selected)
    # 调用 gate.reset_mock 完成 test_joint_publication_reuses_one_gate_and_exact_cutover 此阶段的边界操作
    gate.reset_mock()
    # 保留 result 的实际执行结果，供 joint_publication_reuses_one_gate_and_exact_cutover 核对行为
    result = await service.publish(
        5, 7, publication.PublicationApply(**selected.model_dump(), preview_key=preview["preview_key"])
    )
    # Both commands receive the same pre-acquired instant; neither command owns a commit.
    gate.assert_awaited_once_with(service.session, 5, intent="publish")
    # 核对 joint_publication_reuses_one_gate_and_exact_cutover 的调用或失败契约，防止仅返回成功而漏验副作用
    service.prices.publish.assert_awaited_once_with(5, catalog.id, 7, locked_at=at)
    # 核对 joint_publication_reuses_one_gate_and_exact_cutover 的调用或失败契约，防止仅返回成功而漏验副作用
    service.rules.publish.assert_awaited_once_with(rule, publisher_user_id=7, published_at=at, locked_at=at)
    # 核对 result、at.isoformat 满足 joint_publication_reuses_one_gate_and_exact_cutover 的预期契约
    assert result["published_at"] == at.isoformat()
    # 核对 joint_publication_reuses_one_gate_and_exact_cutover 的调用或失败契约，防止仅返回成功而漏验副作用
    service.session.flush.assert_awaited_once()


# 验证 confirmation_rejects_mutated_drafts_baselines_or_actor 场景，使用独立测试输入和断言
@pytest.mark.parametrize("change", ["price", "catalog_version", "rule_version", "baseline", "actor", "published"])
async def test_confirmation_rejects_mutated_drafts_baselines_or_actor(coordinator, change):
    # 为 confirmation_rejects_mutated_drafts_baselines_or_actor 准备 (service, selected, catalog, rule, prices, _, _, base…
    service, selected, catalog, rule, prices, _, _, baseline = coordinator
    # 为 confirmation_rejects_mutated_drafts_baselines_or_actor 准备 preview 场景数据
    preview = await service.preview(5, 7, selected)
    # Price-row mutations must invalidate confirmation even without a parent version bump.
    if change == "price":
        # 为 confirmation_rejects_mutated_drafts_baselines_or_actor 准备 prices[0]['price_amount'] 场景数据
        prices[0]["price_amount"] = "3"
    # 依据 change 区分处理路径，保证 test_confirmation_rejects_mutated_drafts_baselines_or_actor 只执行适用分支
    elif change == "catalog_version":
        # 推进 catalog.version 的累计状态，让后续判定包含本轮处理结果
        catalog.version += 1
    # 依据 change 区分处理路径，保证 test_confirmation_rejects_mutated_drafts_baselines_or_actor 只执行适用分支
    elif change == "rule_version":
        # 推进 rule.version 的累计状态，让后续判定包含本轮处理结果
        rule.version += 1
    # 依据 change 区分处理路径，保证 test_confirmation_rejects_mutated_drafts_baselines_or_actor 只执行适用分支
    elif change == "baseline":
        # 推进 baseline.id 的累计状态，让后续判定包含本轮处理结果
        baseline.id += 100
    # 依据 change 区分处理路径，保证 test_confirmation_rejects_mutated_drafts_baselines_or_actor 只执行适用分支
    elif change == "published":
        # 为 confirmation_rejects_mutated_drafts_baselines_or_actor 准备 catalog.status 场景数据
        catalog.status = "published"
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 confirmation_rejects_mutated_drafts_baselines_or_actor 通过
    with pytest.raises(ApiBoundaryError, match="pricing publication stale"):
        # 等待 service.publish 完成 test_confirmation_rejects_mutated_drafts_baselines_or_actor 此阶段的边界操作
        await service.publish(
            5,
            8 if change == "actor" else 7,
            publication.PublicationApply(**selected.model_dump(), preview_key=preview["preview_key"]),
        )
    # 核对 confirmation_rejects_mutated_drafts_baselines_or_actor 的调用或失败契约，防止仅返回成功而漏验副作用
    service.prices.publish.assert_not_awaited()
    # 核对 confirmation_rejects_mutated_drafts_baselines_or_actor 的调用或失败契约，防止仅返回成功而漏验副作用
    service.rules.publish.assert_not_awaited()


# 验证 wrong_provider_or_account_cannot_confirm_rule 场景，使用独立测试输入和断言
async def test_wrong_provider_or_account_cannot_confirm_rule(coordinator):
    # 为 wrong_provider_or_account_cannot_confirm_rule 准备 (service, selected, _, rule, *_) 场景数据
    service, selected, _, rule, *_ = coordinator
    # ID lookup is enterprise-scoped; matching IDs still cannot cross the selected account scope.
    rule.provider_account_id = 999
    # 核对此路径按约定抛出异常，避免把无错误返回误判为 wrong_provider_or_account_cannot_confirm_rule 通过
    with pytest.raises(ApiBoundaryError, match="pricing publication scope mismatch"):
        # 等待 service.preview 完成 test_wrong_provider_or_account_cannot_confirm_rule 此阶段的边界操作
        await service.preview(5, 7, selected)


# 定义异步函数 api，接收 monkeypatch
@pytest.fixture
async def api(monkeypatch):
    # HTTP tests keep actual role/tenant guards while replacing only storage and coordination.
    app = FastAPI()
    # 调用 app.include_router 完成 api 此阶段的边界操作
    app.include_router(pricing_api.router)
    # 为 api 准备 user 场景数据
    user = SimpleNamespace(id=7, enterprise_id=5, role="enterprise_owner", is_admin=lambda: False)
    # 为 api 准备 session 场景数据
    session = SimpleNamespace(commit=AsyncMock(), rollback=AsyncMock())

    # 定义异步函数 auth，封装此处处理步骤
    async def auth():
        # 将 user 交还调用方，作为 auth 的处理结果
        return user

    # 定义异步函数 database，封装此处处理步骤
    async def database():
        # 向调用方逐项交付 session
        yield session

    # 为 api 准备 app.dependency_overrides[get_current_user] 场景数据
    app.dependency_overrides[get_current_user] = auth
    # 为 api 准备 app.dependency_overrides[get_db] 场景数据
    app.dependency_overrides[get_db] = database
    # 为 api 准备 service 场景数据
    service = SimpleNamespace(
        preview=AsyncMock(return_value={"preview_key": "a" * 64}),
        publish=AsyncMock(
            return_value={"catalog": {"id": 10}, "rule": {"id": 20}, "published_at": "2026-10-20T00:00:00+00:00"}
        ),
    )
    # 为 api 替换此处依赖，使测试输入和外部副作用可控
    monkeypatch.setattr(pricing_api, "PricingPublicationService", lambda db: service)
    # 把资源使用限定在 httpx.AsyncClient(transport=httpx.ASGITransport(a… 内，退出时交还上下文管理器收尾
    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test") as client:
        # 向调用方逐项交付 (client, user, session, service)
        yield client, user, session, service


# 验证 http_commit_once_and_no_preview_commit 场景，使用独立测试输入和断言
async def test_http_commit_once_and_no_preview_commit(api):
    # 为 http_commit_once_and_no_preview_commit 准备 (client, _, session, _) 场景数据
    client, _, session, _ = api
    # 为 http_commit_once_and_no_preview_commit 准备 selected 场景数据
    selected = {"provider_id": 3, "catalog_id": 10, "rule_id": 20}
    # 保留 response 的实际执行结果，供 http_commit_once_and_no_preview_commit 核对行为
    response = await client.post("/api/v1/quota-eq-pricing-rules/publication/preview", json=selected)
    # 核对 response.status_code 满足 http_commit_once_and_no_preview_commit 的预期契约
    assert response.status_code == 200
    # 核对 http_commit_once_and_no_preview_commit 的调用或失败契约，防止仅返回成功而漏验副作用
    session.commit.assert_not_awaited()
    # 核对 http_commit_once_and_no_preview_commit 的调用或失败契约，防止仅返回成功而漏验副作用
    session.rollback.assert_awaited_once()
    # 调用 session.rollback.reset_mock 完成 test_http_commit_once_and_no_preview_commit 此阶段的边界操作
    session.rollback.reset_mock()
    # 保留 response 的实际执行结果，供 http_commit_once_and_no_preview_commit 核对行为
    response = await client.post(
        "/api/v1/quota-eq-pricing-rules/publication/publish", json={**selected, "preview_key": "a" * 64}
    )
    # 核对 response.status_code 满足 http_commit_once_and_no_preview_commit 的预期契约
    assert response.status_code == 200
    # 核对 http_commit_once_and_no_preview_commit 的调用或失败契约，防止仅返回成功而漏验副作用
    session.commit.assert_awaited_once()
    # 核对 http_commit_once_and_no_preview_commit 的调用或失败契约，防止仅返回成功而漏验副作用
    session.rollback.assert_not_awaited()


# 验证 http_failure_rolls_back_whole_operation 场景，使用独立测试输入和断言
@pytest.mark.parametrize("failure", ["second_item", "commit"])
async def test_http_failure_rolls_back_whole_operation(api, failure):
    # 为 http_failure_rolls_back_whole_operation 准备 (client, _, session, service) 场景数据
    client, _, session, service = api
    # A second-command validation failure and a transaction failure both leave no successful half receipt.
    if failure == "second_item":
        # 为 http_failure_rolls_back_whole_operation 准备 service.publish.side_effect 场景数据
        service.publish.side_effect = ApiBoundaryError("pricing_publication_stale", status_code=409)
    # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
    else:
        # 为 http_failure_rolls_back_whole_operation 准备 session.commit.side_effect 场景数据
        session.commit.side_effect = RuntimeError("controlled commit failure")
    # 保留 response 的实际执行结果，供 http_failure_rolls_back_whole_operation 核对行为
    response = await client.post(
        "/api/v1/quota-eq-pricing-rules/publication/publish",
        json={
            "provider_id": 3,
            "catalog_id": 10,
            "rule_id": 20,
            "preview_key": "a" * 64,
        },
    )
    # 核对 response.status_code、failure 满足 http_failure_rolls_back_whole_operation 的预期契约
    assert response.status_code == (409 if failure == "second_item" else 503)
    # 核对 http_failure_rolls_back_whole_operation 的调用或失败契约，防止仅返回成功而漏验副作用
    session.rollback.assert_awaited_once()
    # 依据 failure 区分处理路径，保证 test_http_failure_rolls_back_whole_operation 只执行适用分支
    if failure == "second_item":
        # 核对 http_failure_rolls_back_whole_operation 的调用或失败契约，防止仅返回成功而漏验副作用
        session.commit.assert_not_awaited()


# 验证 http_tenant_and_publish_permissions_precede_reads 场景，使用独立测试输入和断言
async def test_http_tenant_and_publish_permissions_precede_reads(api):
    # 为 http_tenant_and_publish_permissions_precede_reads 准备 (client, user, _, service) 场景数据
    client, user, _, service = api
    # 为 http_tenant_and_publish_permissions_precede_reads 准备 payload 场景数据
    payload = {"catalog_id": 10, "preview_key": "a" * 64}
    # 核对 Await.status_code、client.post、payload 满足 http_tenant_and_publish_permissions_precede_reads 的预期契约
    assert (
        await client.post("/api/v1/quota-eq-pricing-rules/publication/publish?enterprise_id=99", json=payload)
    ).status_code == 403
    # 为 http_tenant_and_publish_permissions_precede_reads 准备 user.role 场景数据
    user.role = "employee"
    # 核对 Await.status_code、client.post、payload 满足 http_tenant_and_publish_permissions_precede_reads 的预期契约
    assert (await client.post("/api/v1/quota-eq-pricing-rules/publication/publish", json=payload)).status_code == 403
    # 核对 http_tenant_and_publish_permissions_precede_reads 的调用或失败契约，防止仅返回成功而漏验副作用
    service.publish.assert_not_awaited()


# 验证 single_selection_reuses_joint_boundary_without_publishing_other_kind 场景，使用独立测试输入和断言
@pytest.mark.parametrize("selected_kind", ["catalog", "rule"])
async def test_single_selection_reuses_joint_boundary_without_publishing_other_kind(coordinator, selected_kind):
    # 为 single_selection_reuses_joint_boundary_without_publishing_other_kind 准备 (service, selected, _, _, _, gate, _, _…
    service, selected, _, _, _, gate, _, _ = coordinator
    # The combined endpoint supports an explicit one-item publication without changing the other resource.
    selected = publication.PublicationSelection(
        provider_id=selected.provider_id if selected_kind == "rule" else None,
        catalog_id=selected.catalog_id if selected_kind == "catalog" else None,
        rule_id=selected.rule_id if selected_kind == "rule" else None,
    )
    # 为 single_selection_reuses_joint_boundary_without_publishing_other_kind 准备 preview 场景数据
    preview = await service.preview(5, 7, selected)
    # 调用 gate.reset_mock 完成 test_single_selection_reuses_joint_boundary_without_publishing_other_kind 此阶段的边界操作
    gate.reset_mock()
    # 保留 result 的实际执行结果，供 single_selection_reuses_joint_boundary_without_publishing_other_kind 核对行为
    result = await service.publish(
        5, 7, publication.PublicationApply(**selected.model_dump(), preview_key=preview["preview_key"])
    )
    # 核对 result、selected_kind 满足 single_selection_reuses_joint_boundary_without_publishing_other_kind 的预期契约
    assert result["rule" if selected_kind == "catalog" else "catalog"] is None
    # 核对 single_selection_reuses_joint_boundary_without_publishing_other_kind 的调用或失败契约，防止仅返回成功而漏验副作用
    (service.rules.publish if selected_kind == "catalog" else service.prices.publish).assert_not_awaited()
    # 核对 single_selection_reuses_joint_boundary_without_publishing_other_kind 的调用或失败契约，防止仅返回成功而漏验副作用
    gate.assert_awaited_once()


# 验证 publication_errors_have_operator_readable_translations 场景，使用独立测试输入和断言
@pytest.mark.parametrize("lang", ["en", "zh-CN"])
@pytest.mark.parametrize("code", ["pricing_publication_stale", "pricing_publication_scope_mismatch"])
def test_publication_errors_have_operator_readable_translations(lang, code):

    # Lowercase API codes resolve through the existing uppercase locale mapping in both languages.
    from app.i18n import resolve_error_message

    # 为 publication_errors_have_operator_readable_translations 准备 translated 场景数据
    translated = resolve_error_message(code, lang=lang)
    # 核对 translated、code、code.upper 满足 publication_errors_have_operator_readable_translations 的预期契约
    assert translated != code and translated != code.upper()
    # 核对 lang、translated、translated.lower 满足 publication_errors_have_operator_readable_translations 的预期契约
    assert ("preview" in translated.lower()) if lang == "en" else ("预览" in translated)


# 验证 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 场景，使用独立测试输入和断言
@pytest.mark.parametrize("commit_finished", [False, True])
@pytest.mark.parametrize("error_kind", ["driver", "boundary"])
async def test_commit_acknowledgement_failure_is_uncertain_and_hides_internal_details(api, commit_finished, error_kind):
    # 为 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 准备 (client, _, session, _) 场景数据
    client, _, session, _ = api
    # Driver failure may precede COMMIT or follow successful persistence; HTTP must not claim either outcome.
    persisted = {"catalog": False, "rule": False}
    # 定义异步函数 failing_commit，封装此处处理步骤
    async def failing_commit():
        # 依据 commit_finished 区分处理路径，保证 failing_commit 只执行适用分支
        if commit_finished:
            # 通过 persisted.update 维护 failing_commit 的阶段集合，使后续成员处理基于最新状态
            persisted.update(catalog=True, rule=True)
        # 用 error_kind 守住此处前置约束，不满足合法路径时立即拒绝继续
        if error_kind == "boundary":
            # 终止 failing_commit 此条失败路径，将异常交给调用方决定后续处理
            raise ApiBoundaryError("pricing_publication_stale", message="private database driver detail", status_code=409)
        # 终止 failing_commit 此条失败路径，将异常交给调用方决定后续处理
        raise RuntimeError("private database driver detail")
    # 为 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 准备 session.commit.side_effect 场景数据
    session.commit.side_effect = failing_commit
    # Even a failed cleanup must not replace the stable public uncertainty response.
    session.rollback.side_effect = RuntimeError("private rollback detail")
    # 保留 result 的实际执行结果，供 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 核对行为
    result = await client.post("/api/v1/quota-eq-pricing-rules/publication/publish", json={
        "provider_id": 3, "catalog_id": 10, "rule_id": 20, "preview_key": "a" * 64,
    })
    # 核对 result.status_code 满足 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的预期契约
    assert result.status_code == 503
    # 核对 result.text 满足 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的预期契约
    assert "pricing_publication_uncertain" in result.text
    # 核对 result.text 满足 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的预期契约
    assert "private" not in result.text
    # 核对 persisted、commit_finished 满足 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的预期契约
    assert persisted == {"catalog": commit_finished, "rule": commit_finished}
    # 核对 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的调用或失败契约，防止仅返回成功而漏验副作用
    session.commit.assert_awaited_once()
    # 核对 commit_acknowledgement_failure_is_uncertain_and_hides_internal_details 的调用或失败契约，防止仅返回成功而漏验副作用
    session.rollback.assert_awaited_once()


# 验证 unexpected_precommit_failure_is_sanitized 场景，使用独立测试输入和断言
async def test_unexpected_precommit_failure_is_sanitized(api):
    # 为 unexpected_precommit_failure_is_sanitized 准备 (client, _, session, service) 场景数据
    client, _, session, service = api
    # Unknown defects are server failures, not deterministic validation rejection or internal exception disclosure.
    service.publish.side_effect = RuntimeError("private internal detail")
    # 保留 result 的实际执行结果，供 unexpected_precommit_failure_is_sanitized 核对行为
    result = await client.post("/api/v1/quota-eq-pricing-rules/publication/publish", json={
        "catalog_id": 10, "preview_key": "a" * 64,
    })
    # 核对 result.status_code、result.text 满足 unexpected_precommit_failure_is_sanitized 的预期契约
    assert result.status_code == 503 and "pricing_publication_uncertain" in result.text
    # 核对 result.text 满足 unexpected_precommit_failure_is_sanitized 的预期契约
    assert "private" not in result.text
    # 核对 unexpected_precommit_failure_is_sanitized 的调用或失败契约，防止仅返回成功而漏验副作用
    session.commit.assert_not_awaited()


# 验证 uncertain_result_translation_does_not_claim_rollback 场景，使用独立测试输入和断言
@pytest.mark.parametrize("lang", ["en", "zh-CN"])
def test_uncertain_result_translation_does_not_claim_rollback(lang):

    # Both locales instruct operators to verify current state, never to assume the publication failed.
    from app.i18n import resolve_error_message
    # 为 uncertain_result_translation_does_not_claim_rollback 准备 message 场景数据
    message = resolve_error_message("pricing_publication_uncertain", lang=lang)
    # 核对 lang、message 满足 uncertain_result_translation_does_not_claim_rollback 的预期契约
    assert ("verify" in message) if lang == "en" else ("核实" in message)
