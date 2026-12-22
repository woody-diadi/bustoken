"""The account binding owns the exact name sent to an upstream model endpoint."""

# 模块说明：实现 model_identity 的职责、边界和可观察行为。

# 装配 dataclass 依赖，使 model_identity 使用标准接口完成其职责
from dataclasses import dataclass

# 复用共享边界 app.domains.supply.models，避免在本模块复制其规则
from app.domains.supply.models import Provider, ProviderAccount

# 复用共享边界 app.domains.supply.provider_catalog，避免在本模块复制其规则
from app.domains.supply.provider_catalog import ProviderAccountModel


# 业务意图：Preserve discovered remote identity; never substitute a client alias.
def upstream_model_name(binding: ProviderAccountModel) -> str:
    """Preserve discovered remote identity; never substitute a client alias."""
    # 准备 name，作为当前流程的中间状态或输出数据。
    name = binding.remote_model_id
    # 根据 not isinstance(name, str) or not name.strip() 选择对应业务分支。
    if not isinstance(name, str) or not name.strip():
        # 显式终止当前流程并向上层传递可识别的错误。
        raise ValueError("account_model_remote_identity_missing")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return name


# 业务意图：Detached immutable identity used by the transport after its read session closes.
@dataclass(frozen=True)
class UpstreamModelIdentity:
    """Detached immutable identity used by the transport after its read session closes."""

    # 准备 id，作为当前流程的中间状态或输出数据。
    id: int
    # 准备 model_name，作为当前流程的中间状态或输出数据。
    model_name: str


def binding_endpoint_identity(account: ProviderAccount, provider: Provider) -> str:
    """Fence capability evidence to the account's endpoint and credential generation."""

    # 装配 hashlib 依赖，使 binding_endpoint_identity 使用标准接口完成其职责
    import hashlib

    # 装配 json 依赖，使 binding_endpoint_identity 使用标准接口完成其职责
    import json

    # 为 binding_endpoint_identity 固定 identity 的成员与顺序，后续处理以此集合为边界
    identity = {
        "account_id": account.id,
        "enterprise_id": account.enterprise_id,
        "provider_id": provider.id,
        "endpoint": getattr(account, "base_url", None) or provider.api_base_url,
        "credential_id": getattr(account, "credential_id", None),
        "credential_generation": getattr(account, "credential_generation", 1),
        "auth_scheme": getattr(account, "auth_scheme", None),
    }
    # 将 hashlib.sha256(…).hexdigest、hashlib.sha256、json.dumps… 交还调用方，作为 binding_endpoint_identity 的处理结果
    return hashlib.sha256(json.dumps(identity, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
