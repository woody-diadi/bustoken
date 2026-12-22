"""Durable tenant-scoped import receipts, source mappings and audit evidence."""

# 装配 datetime 依赖，使 models_dev_models 使用标准接口完成其职责
from datetime import datetime

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import JSON, BigInteger, ForeignKey, Index, Integer, String, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import UtcDateTime


# 定义 ModelsDevImportReceipt，集中描述该类型的数据与行为
class ModelsDevImportReceipt(Base):
    # 保存 __tablename__ 的阶段状态，供 models_dev_models 后续判断与输出复用
    __tablename__ = "models_dev_import_receipts"
    # 为 models_dev_models 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        UniqueConstraint("enterprise_id", "preview_token", name="uq_models_dev_import_receipt"),
        Index("ix_models_dev_import_receipts_enterprise", "enterprise_id", "id"),
        {"info": {"domain": "accounting"}, "comment": "models.dev 手动导入审计与幂等回执"},
    )
    # 经 mapped_column 取得 id，供 models_dev_models 后续步骤使用
    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True, comment="回执 ID")
    # 经 mapped_column 取得 enterprise_id，供 models_dev_models 后续步骤使用
    enterprise_id: Mapped[int] = mapped_column(Integer, ForeignKey("enterprises.id"), nullable=False, comment="所属企业")
    # 经 mapped_column 取得 preview_token，供 models_dev_models 后续步骤使用
    preview_token: Mapped[str] = mapped_column(String(64), nullable=False, comment="绑定预览输入与目标版本的摘要")
    # 经 mapped_column 取得 actor_user_id，供 models_dev_models 后续步骤使用
    actor_user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False, comment="导入操作人")
    # 经 mapped_column 取得 payload，供 models_dev_models 后续步骤使用
    payload: Mapped[dict] = mapped_column(JSON, nullable=False, comment="来源身份、映射、差异及幂等结果")
    # 经 mapped_column 取得 created_at，供 models_dev_models 后续步骤使用
    created_at: Mapped[datetime] = mapped_column(UtcDateTime, nullable=False, comment="导入时间 UTC")
