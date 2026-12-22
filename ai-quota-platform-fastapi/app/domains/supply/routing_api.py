"""Enterprise collection routes: explicit targets, atomic revisions and shared simulation."""

# 装配 Iterable 依赖，使 routing_api 使用标准接口完成其职责
from collections.abc import Iterable

# 装配 cast 依赖，使 routing_api 使用标准接口完成其职责
from typing import cast

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import APIRouter, Body, Depends, HTTPException, Request

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import AsyncSession

# 复用共享边界 app.core.database，避免在本模块复制其规则
from app.core.database import get_db

# 复用共享边界 app.core.deps，避免在本模块复制其规则
from app.core.deps import get_current_user

# 复用共享边界 app.domains.accounting.rate_models，避免在本模块复制其规则
from app.domains.accounting.rate_models import ModelCollection

# 复用共享边界 app.domains.supply.api_support，避免在本模块复制其规则
from app.domains.supply.api_support import _enterprise_id, _is_configuration_manager, _public, _response

# 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
from app.domains.supply.collection_candidates import resolve_collection_candidates, save_collection_route

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import RoutingPolicy

# 复用共享边界 app.domains.supply.routing_service，避免在本模块复制其规则
from app.domains.supply.routing_service import RoutingPolicyLike, evaluate_policies


# 经 APIRouter 取得 router，供 routing_api 后续步骤使用
router = APIRouter(prefix="/api/v1/routing", tags=["Collection routing"])


# 定义函数 authorize_write，接收 user, owner
def authorize_write(user, owner):
    # 用 _is_configuration_manager、user 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not _is_configuration_manager(user):
        # 终止 authorize_write 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(403, "ENTERPRISE_BUSINESS_READ_ONLY")
    # 将 _enterprise_id、user、owner 交还调用方，作为 authorize_write 的处理结果
    return _enterprise_id(user, owner)


# 定义异步函数 list_policies，接收 request, enterprise_id, collection_id, db, user
@router.get("/policies")
async def list_policies(
    request: Request,
    enterprise_id: int | None = None,
    collection_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 _enterprise_id 取得 owner，供 list_policies 后续步骤使用
    owner = _enterprise_id(user, enterprise_id)
    # 经 select(…).where 取得 stmt，供 list_policies 后续步骤使用
    stmt = select(RoutingPolicy).where(RoutingPolicy.enterprise_id == owner, RoutingPolicy.status == "active")
    # 依据 collection_id 区分处理路径，保证 list_policies 只执行适用分支
    if collection_id is not None:
        # 经 stmt.where 取得 stmt，供 list_policies 后续步骤使用
        stmt = stmt.where(RoutingPolicy.collection_id == collection_id)
    # 将 _response、request、_public、row、Await.all 交还调用方，作为 list_policies 的处理结果
    return _response(request, [_public(row) for row in (await db.scalars(stmt.order_by(RoutingPolicy.id))).all()])


# 定义异步函数 save_policy，接收 db, user, body, existing
async def save_policy(db, user, body, existing=None):
    # 经 authorize_write 取得 owner，供 save_policy 后续步骤使用
    owner = authorize_write(user, body.get("enterprise_id"))
    # 保存 collection_id 的阶段状态，供 save_policy 后续判断与输出复用
    collection_id = body.get("collection_id") if existing is None else existing.collection_id
    # 异步调用完成后保留 collection，供 save_policy 后续步骤使用
    collection = await db.scalar(
        select(ModelCollection)
        .where(ModelCollection.id == collection_id, ModelCollection.enterprise_id == owner)
        .with_for_update()
    )
    # 用 collection 守住此处前置约束，不满足合法路径时立即拒绝继续
    if collection is None:
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "collection_not_found")
    # 用 existing、existing.version、body.get 守住此处前置约束，不满足合法路径时立即拒绝继续
    if existing is not None and body.get("expected_version") != existing.version:
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "routing_version_conflict")
    # 经 body.get 取得 targets，供 save_policy 后续步骤使用
    targets = body.get("targets", existing.targets if existing else None)
    # 用 targets、isinstance、list 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not isinstance(targets, list) or not targets:
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, "route_targets_required")
    # 经 body.get 取得 condition，供 save_policy 后续步骤使用
    condition = body.get("condition_type", existing.condition_type if existing else "default")
    # 经 body.get 取得 config，供 save_policy 后续步骤使用
    config = body.get("condition_config", existing.condition_config if existing else {})
    # 用 condition、isinstance、config、dict 守住此处前置约束，不满足合法路径时立即拒绝继续
    if condition not in {"default", "access_key", "model"} or not isinstance(config, dict):
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, "route_condition_invalid")
    # 依据 condition 区分处理路径，保证 save_policy 只执行适用分支
    if condition == "access_key":

        # 复用共享边界 app.domains.governance.models，避免在本模块复制其规则
        from app.domains.governance.models import AccessKey

        # 经 config.get 取得 keys，供 save_policy 后续步骤使用
        keys = config.get("access_key_ids")
        # 用 keys、any、isinstance、list、value 守住此处前置约束，不满足合法路径时立即拒绝继续
        if (
            not isinstance(keys, list)
            or not keys
            or any(isinstance(value, bool) or not isinstance(value, int) or value <= 0 for value in keys)
        ):
            # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(422, "route_access_keys_required")
        # 经 set 取得 owned，供 save_policy 后续步骤使用
        owned = set(
            (
                await db.scalars(select(AccessKey.id).where(AccessKey.enterprise_id == owner, AccessKey.id.in_(keys)))
            ).all()
        )
        # 用 owned、set、keys 守住此处前置约束，不满足合法路径时立即拒绝继续
        if owned != set(keys):
            # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
            raise HTTPException(403, "route_access_key_scope_mismatch")
    # 经 int 取得 traffic，供 save_policy 后续步骤使用
    traffic = int(body.get("traffic_percent", existing.traffic_percent if existing else 100))
    # 用 traffic 守住此处前置约束，不满足合法路径时立即拒绝继续
    if not 1 <= traffic <= 100:
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, "route_traffic_percent_invalid")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 异步调用完成后保留 row，供 save_policy 后续步骤使用
        row = await save_collection_route(db, owner, collection.id, targets, user.id)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except (ValueError, KeyError, TypeError) as exc:
        # 终止 save_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(422, str(exc)) from None
    # 为 save_policy 固定 (row.condition_type, row.condition_config) 的成员与顺序，后续处理以此集合为边界
    row.condition_type, row.condition_config = condition, config
    # 保存 row.traffic_percent 的阶段状态，供 save_policy 后续判断与输出复用
    row.traffic_percent = traffic
    # 经 int 取得 row.priority，供 save_policy 后续步骤使用
    row.priority = int(body.get("priority", existing.priority if existing else 100))
    # 保存 row.name 的阶段状态，供 save_policy 后续判断与输出复用
    row.name = str(body.get("name", existing.name if existing else row.name))[:128]
    # 经 bool 取得 row.enabled，供 save_policy 后续步骤使用
    row.enabled = bool(body.get("enabled", existing.enabled if existing else True))
    # 提交事务，使本次数据库变更生效
    await db.commit()
    # 将 row 交还调用方，作为 save_policy 的处理结果
    return row


# 定义异步函数 create_policy，接收 request, body, db, user
@router.post("/policies")
async def create_policy(
    request: Request, body: dict = Body(...), db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    # 将 _response、request、_public、save_policy、db 交还调用方，作为 create_policy 的处理结果
    return _response(request, _public(await save_policy(db, user, body)), status_code=201)


# 定义异步函数 policy_detail，接收 policy_id, request, enterprise_id, db, user
@router.get("/policies/{policy_id:int}")
async def policy_detail(
    policy_id: int,
    request: Request,
    enterprise_id: int | None = None,
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 _enterprise_id 取得 owner，供 policy_detail 后续步骤使用
    owner = _enterprise_id(user, enterprise_id)
    # 异步调用完成后保留 row，供 policy_detail 后续步骤使用
    row = await db.get(RoutingPolicy, policy_id)
    # 用 row、row.enterprise_id、owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None or row.enterprise_id != owner:
        # 终止 policy_detail 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(404, "route_not_found")
    # 将 _response、request、_public、row 交还调用方，作为 policy_detail 的处理结果
    return _response(request, _public(row))


# 定义异步函数 update_policy，接收 policy_id, request, body, db, user
@router.put("/policies/{policy_id:int}")
async def update_policy(
    policy_id: int,
    request: Request,
    body: dict = Body(...),
    db: AsyncSession = Depends(get_db),
    user=Depends(get_current_user),
):
    # 经 authorize_write 取得 owner，供 update_policy 后续步骤使用
    owner = authorize_write(user, body.get("enterprise_id"))
    # 异步调用完成后保留 row，供 update_policy 后续步骤使用
    row = await db.scalar(
        select(RoutingPolicy)
        .where(RoutingPolicy.id == policy_id, RoutingPolicy.enterprise_id == owner)
        .with_for_update()
    )
    # 用 row、row.status 守住此处前置约束，不满足合法路径时立即拒绝继续
    if row is None or row.status != "active":
        # 终止 update_policy 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(409, "route_revision_retired")
    # 将 _response、request、_public、save_policy、db 交还调用方，作为 update_policy 的处理结果
    return _response(request, _public(await save_policy(db, user, body, row)))


# 定义异步函数 simulate，接收 request, body, db, user
@router.post("/simulations")
async def simulate(
    request: Request, body: dict = Body(...), db: AsyncSession = Depends(get_db), user=Depends(get_current_user)
):
    # 经 _enterprise_id 取得 owner，供 simulate 后续步骤使用
    owner = _enterprise_id(user, body.get("enterprise_id"))
    # 用 owner 守住此处前置约束，不满足合法路径时立即拒绝继续
    if owner is None:
        # 终止 simulate 此条失败路径，将异常交给调用方决定后续处理
        raise HTTPException(400, "enterprise_selection_required")
    # 经 int 取得 collection_id，供 simulate 后续步骤使用
    collection_id = int(body["collection_id"])
    # 按查询约定提取 rows，让后续逻辑区分空结果和实际记录
    rows = (
        await db.scalars(
            select(RoutingPolicy).where(
                RoutingPolicy.enterprise_id == owner,
                RoutingPolicy.collection_id == collection_id,
                RoutingPolicy.status == "active",
                RoutingPolicy.enabled.is_(True),
            )
        )
    ).all()
    # 经 str 取得 entropy，供 simulate 后续步骤使用
    entropy = str(body.get("request_id", "simulation"))
    # 经 evaluate_policies 取得 evaluation，供 simulate 后续步骤使用
    evaluation = evaluate_policies(
        cast(Iterable[RoutingPolicyLike], rows),
        model=str(body.get("model", "")),
        access_key_id=body.get("access_key_id"),
        entropy_key=entropy,
    )
    # 保存 candidates 的阶段状态，供 simulate 后续判断与输出复用
    candidates = (
        []
        if evaluation.matched is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else await resolve_collection_candidates(
            db, owner, collection_id, evaluation.matched, str(body.get("protocol", "openai_chat")), entropy
        )
    )

    # 复用共享边界 app.domains.supply.collection_candidates，避免在本模块复制其规则
    from app.domains.supply.collection_candidates import explain_collection_exclusions

    # 保存 source_exclusions 的阶段状态，供 simulate 后续判断与输出复用
    source_exclusions = (
        []
        if evaluation.matched is None
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else await explain_collection_exclusions(
            db, owner, collection_id, evaluation.matched, str(body.get("protocol", "openai_chat"))
        )
    )
    # 将 _response、request、collection_id、candidates、evaluation… 交还调用方，作为 simulate 的处理结果
    return _response(
        request,
        {
            "collection_id": collection_id,
            "matched_policy_id": evaluation.matched.id if evaluation.matched else None,
            "candidates": candidates,
            "excluded": [*evaluation.excluded, *source_exclusions],
            "ready": bool(candidates),
            "reason": None if candidates else "no_explicit_eligible_collection_source",
            "runtime_limits_checked": False,
        },
    )
