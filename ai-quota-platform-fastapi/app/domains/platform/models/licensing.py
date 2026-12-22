"""保存同一数据库部署的完整签名授权；不存可直接修改的有效人数上限。"""

# 完整文件和修订高水位共用单行事务，防止并发导入覆盖较新授权。
from sqlalchemy import CheckConstraint, Integer, String, Text, UniqueConstraint

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.orm import Mapped, mapped_column

# 复用共享边界 app.domains.base，避免在本模块复制其规则
from app.domains.base import Base

# 复用共享边界 app.domains.model_support，避免在本模块复制其规则
from app.domains.model_support import TimestampMixin, VersionMixin


class LicensingInstallation(TimestampMixin, VersionMixin, Base):
    """显式初始化的部署标识和最近接受的完整授权文件。"""

    # 单库单部署与 P0 人数口径一致；初始化时生成 ID，不把它写进所有安装的种子。
    __tablename__ = "licensing_installations"
    # 为 licensing 固定 __table_args__ 的成员与顺序，后续处理以此集合为边界
    __table_args__ = (
        CheckConstraint("id = 1", name="licensing_installation_singleton"),
        CheckConstraint("accepted_revision >= 0", name="licensing_installation_revision"),
        CheckConstraint("version > 0", name="licensing_installation_version"),
        UniqueConstraint("deployment_id", name="uq_licensing_installations_deployment"),
        {"comment": "部署授权状态；签名文件验签后才能解释为有效权益"},
    )
    # 显式唯一行，避免状态读取默默创建部署或者多个 worker 各自绑定不同部署。
    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=False, comment="唯一部署行，固定为 1")
    # 经 mapped_column 取得 deployment_id，供 licensing 后续步骤使用
    deployment_id: Mapped[str] = mapped_column(String(32), nullable=False, comment="初始化生成的部署标识")
    # 高水位仅用于正常导入回放保护；数据库/镜像回滚仍属于已说明的技术边界。
    accepted_revision: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0", comment="已接受商业授权的最大修订号"
    )
    # 经 mapped_column 取得 signed_document，供 licensing 后续步骤使用
    signed_document: Mapped[str | None] = mapped_column(
        Text, nullable=True, comment="完整签名商业授权；不能信任未验签列"
    )
    # 经 mapped_column 取得 document_digest，供 licensing 后续步骤使用
    document_digest: Mapped[str | None] = mapped_column(
        String(64), nullable=True, comment="受保护头、载荷和签名的 SHA256"
    )
