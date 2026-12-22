"""
脱敏规则模型，定义 MaskingRule 模型，映射数据库中的 masking_rules 表。

该模型定义了数据脱敏规则，用于对 API 请求/响应中的敏感数据进行自动脱敏处理。
支持三种规则类型：regex（正则匹配）、keyword（关键词替换）、position（位置脱敏）。
规则通过 enterprise_id 关联到特定企业，支持优先级排序和启用/禁用状态管理。

字段说明：
    - enterprise_id: 所属企业ID
    - name: 规则名称
    - rule_type: 规则类型（regex/keyword/position）
    - pattern: 匹配模式（正则表达式/关键词/位置描述）
    - replacement: 替换文本，默认 "****"
    - mask_mode: 脱敏模式（full/partial/replace）
    - priority: 优先级，数值越大优先级越高
    - is_active: 是否启用
"""

# 模块说明：实现 masking_rule 的职责、边界和可观察行为。

# 装配 UTC, datetime 依赖，使 masking_rule 使用标准接口完成其职责
from datetime import UTC, datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# Public timestamps identify UTC and never trigger expired-column lazy loads.
from app.domains.model_support import loaded_column_value

# 复用共享边界 app.utils.serialization，避免在本模块复制其规则
from app.utils.serialization import json_value


# 业务意图：脱敏规则模型，映射数据库中的 masking_rules 表。
class MaskingRule(Base):
    """
    脱敏规则模型，映射数据库中的 masking_rules 表。

    该模型定义了数据脱敏规则，用于对 API 请求/响应中的敏感数据进行自动脱敏处理。
    支持三种规则类型：regex（正则匹配）、keyword（关键词替换）、position（位置脱敏）。
    规则通过 enterprise_id 关联到特定企业，支持优先级排序和启用/禁用状态管理。
    通过 (enterprise_id, name) 唯一约束确保每个企业的规则名称唯一。
    """

    # 声明 __tablename__，固定模型映射或运行时配置约束。
    __tablename__ = "masking_rules"

    # 调用 Column 获取 id，供后续业务分支继续处理。
    id = Column(Integer, primary_key=True, autoincrement=True)
    # 调用 Column 获取 enterprise_id，供后续业务分支继续处理。
    enterprise_id = Column(Integer, ForeignKey("enterprises.id"), nullable=False, index=True)
    # 调用 Column 获取 name，供后续业务分支继续处理。
    name = Column(String(100), nullable=False)
    # 调用 Column 获取 rule_type，供后续业务分支继续处理。
    rule_type = Column(String(16), nullable=False, comment="regex/keyword/position")
    # 调用 Column 获取 pattern，供后续业务分支继续处理。
    pattern = Column(Text, nullable=False)
    # 调用 Column 获取 replacement，供后续业务分支继续处理。
    replacement = Column(String(200), default="****")
    # 调用 Column 获取 mask_mode，供后续业务分支继续处理。
    mask_mode = Column(String(16), default="full", comment="full/partial/replace")
    # 调用 Column 获取 priority，供后续业务分支继续处理。
    priority = Column(Integer, default=0)
    # 调用 Column 获取 is_active，供后续业务分支继续处理。
    is_active = Column(Boolean, default=True)
    # 调用 Column 获取 created_at，供后续业务分支继续处理。
    created_at = Column(DateTime, server_default=func.now())
    # 调用 Column 获取 updated_at，供后续业务分支继续处理。
    updated_at = Column(
        DateTime,
        server_default=func.now(),
        onupdate=lambda: datetime.now(UTC).replace(tzinfo=None),
    )
    # 调用 Column 获取 deleted_at，供后续业务分支继续处理。
    deleted_at = Column(DateTime, nullable=True)

    # 准备 __table_args__，作为当前流程的中间状态或输出数据。
    __table_args__ = (UniqueConstraint("enterprise_id", "name", name="uk_masking_enterprise_name"),)

    # 业务意图：将脱敏规则对象转换为字典形式，用于 API 响应序列化。
    def to_dict(self) -> dict:
        """
        将脱敏规则对象转换为字典形式，用于 API 响应序列化。

        输出包含规则的所有字段，时间字段以 ISO 8601 格式字符串返回。

        返回：
            dict: 包含脱敏规则所有公开信息的字典。
        """
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return {
            "id": self.id,
            "enterprise_id": self.enterprise_id,
            "name": self.name,
            "rule_type": self.rule_type,
            "pattern": self.pattern,
            "replacement": self.replacement,
            "mask_mode": self.mask_mode,
            "priority": self.priority,
            "is_active": self.is_active,
            "created_at": json_value(loaded_column_value(self, "created_at")),
            "updated_at": json_value(loaded_column_value(self, "updated_at")),
        }
