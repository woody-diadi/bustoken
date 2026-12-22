"""升级 StrEnum 后保留既有日志格式与 JSON 字符串值。"""

# 反射枚举成员以覆盖全部已迁移类型，避免只验证一个示例。
from enum import StrEnum

# 装配 import_module 依赖，使 test_string_enum_compatibility 使用标准接口完成其职责
from importlib import import_module

# 装配 json 依赖，使 test_string_enum_compatibility 使用标准接口完成其职责
import json

# 装配 pytest 依赖，使 test_string_enum_compatibility 使用标准接口完成其职责
import pytest


# 这些模块的枚举原先同时继承 str 与 Enum，升级须保持对外表示。
ENUM_MODULES = (
    "app.i18n.config",
    "app.domains.accounting.contracts",
    "app.domains.accounting.gateway_runtime",
    "app.domains.accounting.pricing_contracts",
    "app.domains.costing.contracts",
    "app.domains.credentials.key_provider",
    "app.domains.supply.provider_caps",
    "app.domains.supply.provider_registry",
    "app.domains.supply.quota_runtime.contracts",
    "app.domains.supply.scheduler_runtime.attempts",
    "app.domains.supply.scheduler_runtime.contracts",
    "app.domains.supply.scheduler_runtime.snapshots",
)


def migrated_enums() -> list[type[StrEnum]]:
    """收集模块自身声明的字符串枚举，不重复计算导入的别名。"""
    # 仅选择本模块定义的类型，枚举基类和外部导入不属于本次集合。
    classes = []
    # 逐轮处理 ENUM_MODULES，使 migrated_enums 按声明的范围推进
    for name in ENUM_MODULES:
        # 为 migrated_enums 准备 module 场景数据
        module = import_module(name)
        # 通过 classes.extend 维护 migrated_enums 的阶段集合，使后续成员处理基于最新状态
        classes.extend(
            value
            for value in vars(module).values()
            if isinstance(value, type) and issubclass(value, StrEnum) and value.__module__ == name
        )
    # 将 classes 交还调用方，作为 migrated_enums 的处理结果
    return classes


# 同时覆盖默认格式、宽度对齐和精度截断，后两者不能仅靠 __str__ 兼容。
@pytest.mark.parametrize("enum_type", migrated_enums(), ids=lambda value: value.__name__)
def test_enum_representation_remains_compatible(enum_type: type[StrEnum]) -> None:
    """所有成员保持旧名称表示、比较和 JSON 值契约。"""
    # 别名由 Enum 统一映射，遍历规范成员即可覆盖实际的成员表示。
    for member in enum_type:
        # 为 enum_representation_remains_compatible 准备 expected 场景数据
        expected = f"{enum_type.__name__}.{member.name}"
        # 核对 expected、str、member 满足 enum_representation_remains_compatible 的预期契约
        assert str(member) == expected
        # 逐轮处理 此处限定的输入，使 test_enum_representation_remains_compatible 按声明的范围推进
        for spec in ("", ">25", ".3"):
            # 核对 format、member、spec、expected 满足 enum_representation_remains_compatible 的预期契约
            assert format(member, spec) == format(expected, spec)
        # JSON 仍输出底层字符串值；格式兼容不能改变持久化或协议值。
        assert member == member.value
        # 核对 member.value、json.loads、json.dumps 满足 enum_representation_remains_compatible 的预期契约
        assert json.loads(json.dumps(member)) == member.value
