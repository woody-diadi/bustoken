"""商业分级目录、签名载荷、授权管理及 P2 动作准入契约。"""

# 目录描述与签名载荷分别建模；P1 管理响应不替代 P2 运行时守卫。
from typing import Annotated, Literal

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import BaseModel, ConfigDict, Field, model_validator


# 组件组合不会产生第三种产品版本。
Edition = Literal["community", "commercial"]
# 保存 LicenseVerification 的阶段状态，供 licensing 后续判断与输出复用
LicenseVerification = Literal["verified", "expired", "not_yet_valid", "invalid"]
# 签名载荷使用严格整数及稳定标识，拒绝 bool、浮点数、通配符和隐式转换。
LicenseKind = Literal["community_policy", "commercial_license"]
# 保存 LicenseInteger 的阶段状态，供 licensing 后续判断与输出复用
LicenseInteger = Annotated[int, Field(strict=True, ge=1, le=2147483647)]
# 保存 LicenseInstant 的阶段状态，供 licensing 后续判断与输出复用
LicenseInstant = Annotated[int, Field(strict=True, ge=0, le=253402300799)]
# 保存 DeploymentId 的阶段状态，供 licensing 后续判断与输出复用
DeploymentId = Annotated[str, Field(pattern=r"^[0-9a-f]{32}$")]
# 保存 ComponentKey 的阶段状态，供 licensing 后续判断与输出复用
ComponentKey = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")]


class LicensingConditionalDependencyRead(BaseModel):
    """声明特定使用场景所需的额外组件，避免把依赖自动当作已授予权益。"""

    # 场景标识只作目录契约，P0 不解释它为可执行规则。
    model_config = ConfigDict(frozen=True)
    # 固定 key 的字段类型边界，供构造与后续校验保持一致
    key: str
    # 固定 when 的字段类型边界，供构造与后续校验保持一致
    when: Literal["sla_report", "scheduled_delivery"]


class LicensingComponentRead(BaseModel):
    """描述确认后的功能分级、显式依赖及必须保留的安全边界。"""

    # 冻结公共目录；目录归属不能替代签名文件授予客户的商业权益。
    model_config = ConfigDict(frozen=True)
    # 稳定能力键不接受通配符，后续授权必须逐项列举。
    key: str = Field(pattern=r"^[a-z][a-z0-9_]*(?:\.[a-z][a-z0-9_]*)+$")
    # 名称和范围用于评审现有业务的最小授权单元。
    name: str
    # 固定 description 的字段类型边界，供构造与后续校验保持一致
    description: str
    # 组件所属版本只描述目录分类，不授予商业权益。
    edition: Edition
    # 保存 decision_status 的阶段状态，供 licensing 后续判断与输出复用
    decision_status: Literal["confirmed"] = "confirmed"
    # 依赖显式列举；不能因为购买一个组件就授予整个目录。
    dependencies: tuple[str, ...] = ()
    # 报表内容和分发方式分别授权，组合场景需要双方都明确获授。
    conditional_dependencies: tuple[LicensingConditionalDependencyRead, ...] = ()
    # 安全、历史记录和已承接责任不应被未来的新操作门禁阻断。
    protected_operations: tuple[str, ...] = ()


class LicensingCatalogRead(BaseModel):
    """提供已确认目录；组件目录不等于当前客户的授权功能集合。"""

    # 元数据标明确认后的目录修订及仅有的两种版本。
    catalog_revision: str
    # 保存 catalog_status 的阶段状态，供 licensing 后续判断与输出复用
    catalog_status: Literal["confirmed"] = "confirmed"
    # 为 licensing 固定 editions 的成员与顺序，后续处理以此集合为边界
    editions: tuple[Edition, ...] = ("community", "commercial")
    # 完整列举现有组件，不根据版名隐式展开权益。
    components: tuple[LicensingComponentRead, ...]


class LicensingStatusRead(BaseModel):
    """报告验签后的授权、实时人数和本轮实际守卫范围。"""

    # 当前 P2 守卫覆盖已接入的商业组件与账号增长，现有任务收尾不据此阻断。
    stage: Literal["p2_enforcement"] = "p2_enforcement"
    # 保存 enforcement_enabled 的阶段状态，供 licensing 后续判断与输出复用
    enforcement_enabled: Literal[True] = True
    # 该标记只表示至少一个真实操作守卫已启用，不代替逐组件清单。
    user_admission_enforced: Literal[True] = True
    # 为 licensing 固定 enforced_components 的成员与顺序，后续处理以此集合为边界
    enforced_components: tuple[
        Literal[
            "reports.delivery_automation",
            "operations.sla",
            "audit.compliance",
            "integrations.sso",
            "integrations.oa_offboarding",
            "workflow.approval_templates",
            "branding.customization",
            "security.content_safety",
        ],
        ...,
    ] = (
        "reports.delivery_automation",
        "operations.sla",
        "audit.compliance",
        "integrations.sso",
        "integrations.oa_offboarding",
        "workflow.approval_templates",
        "branding.customization",
        "security.content_safety",
    )
    # 固定 license_verification 的字段类型边界，供构造与后续校验保持一致
    license_verification: LicenseVerification
    # 保存 effective_edition 的阶段状态，供 licensing 后续判断与输出复用
    effective_edition: Edition | None = None
    # 人数口径和目录已确认，当前客户的有效权益必须单独展示。
    catalog_revision: str
    # 保存 catalog_status 的阶段状态，供 licensing 后续判断与输出复用
    catalog_status: Literal["confirmed"] = "confirmed"
    # 保存 user_count_policy 的阶段状态，供 licensing 后续判断与输出复用
    user_count_policy: Literal["enabled_undeleted_accounts"] = "enabled_undeleted_accounts"
    # 保存 user_count_policy_status 的阶段状态，供 licensing 后续判断与输出复用
    user_count_policy_status: Literal["confirmed"] = "confirmed"
    # 保存 count_scope 的阶段状态，供 licensing 后续判断与输出复用
    count_scope: Literal["deployment"] = "deployment"
    # 同一部署全体启用且未删除账号按主键计数，包括管理员和企业主。
    user_count: int = Field(ge=0)
    # 上限由内置策略或商业签名文件提供，不在响应模型中另写一个可编辑默认值。
    community_user_limit: LicenseInteger
    # 保存 authorized_user_limit 的阶段状态，供 licensing 后续判断与输出复用
    authorized_user_limit: LicenseInteger | None = None
    # 保存 user_limit_exceeded 的阶段状态，供 licensing 后续判断与输出复用
    user_limit_exceeded: bool | None = None
    # 仅描述人数所需的最低版本，不能据此声称已导入或验证授权。
    commercial_license_required_by_people: bool
    # 固定 minimum_edition_by_people 的字段类型边界，供构造与后续校验保持一致
    minimum_edition_by_people: Edition
    # 初始化与导入的状态单独展示；未初始化也可验证内置社区策略。
    deployment_id: DeploymentId | None = None
    # 保存 installation_version 的阶段状态，供 licensing 后续判断与输出复用
    installation_version: int = 0
    # 高水位用于签发下一修订，不能把数据库列单独当作有效权益。
    accepted_revision: int = Field(default=0, ge=0)
    # 固定 license_source 的字段类型边界，供构造与后续校验保持一致
    license_source: Literal["community_policy", "commercial_license"]
    # 保存 license_id 的阶段状态，供 licensing 后续判断与输出复用
    license_id: str | None = None
    # 保存 license_revision 的阶段状态，供 licensing 后续判断与输出复用
    license_revision: int = 0
    # 为 licensing 固定 authorized_components 的成员与顺序，后续处理以此集合为边界
    authorized_components: tuple[str, ...] = ()
    # 保存 expires_at 的阶段状态，供 licensing 后续判断与输出复用
    expires_at: LicenseInstant | None = None
    # 保存 verification_error_code 的阶段状态，供 licensing 后续判断与输出复用
    verification_error_code: str | None = None


class LicensingActionRead(BaseModel):
    """一个动作的授权准入；角色和租户权限仍由业务入口检查。"""

    # 不包含原始人数值，稳定拒绝原因供页面国际化展示。
    allowed: bool
    # 保存 reason_code 的阶段状态，供 licensing 后续判断与输出复用
    reason_code: str | None = None


class LicensingCapabilitiesRead(BaseModel):
    """不含部署敏感信息的有限动作可用性列表。"""

    # 独立命名空间不覆盖用户角色 capabilities 或 * 权限。
    stage: Literal["p2_enforcement"] = "p2_enforcement"
    # 固定 actions 的字段类型边界，供构造与后续校验保持一致
    actions: dict[str, LicensingActionRead]


class LicensingPayload(BaseModel):
    """完整权益快照，签名覆盖人数、组件、产品、部署和有效期。"""

    # 未识别字段必须拒绝，防止后续字段被旧验证器静默忽略。
    model_config = ConfigDict(extra="forbid", frozen=True)
    # 固定签发者与受众不接受文件指定的远程信任源。
    issuer: Literal["bustoken"]
    # 固定 audience 的字段类型边界，供构造与后续校验保持一致
    audience: Literal["bustoken-self-hosted"]
    # 固定 kind 的字段类型边界，供构造与后续校验保持一致
    kind: LicenseKind
    # 固定 edition 的字段类型边界，供构造与后续校验保持一致
    edition: Edition
    # 经 Field 取得 catalog_revision，供 licensing 后续步骤使用
    catalog_revision: str = Field(min_length=1, max_length=64)
    # 修订号在同一部署上递增，商业组件仅列出实际购买的集合。
    license_id: DeploymentId
    # 固定 revision 的字段类型边界，供构造与后续校验保持一致
    revision: LicenseInteger
    # 固定 deployment_id 的字段类型边界，供构造与后续校验保持一致
    deployment_id: DeploymentId | None
    # 固定 count_scope 的字段类型边界，供构造与后续校验保持一致
    count_scope: Literal["deployment"]
    # 固定 user_count_policy 的字段类型边界，供构造与后续校验保持一致
    user_count_policy: Literal["enabled_undeleted_accounts"]
    # 固定 max_users 的字段类型边界，供构造与后续校验保持一致
    max_users: LicenseInteger
    # 经 Field 取得 components，供 licensing 后续步骤使用
    components: tuple[ComponentKey, ...] = Field(max_length=64)
    # UTC 秒明确编码签发、生效、截止；null 截止表示签发者明确给出永久授权。
    issued_at: LicenseInstant
    # 固定 not_before 的字段类型边界，供构造与后续校验保持一致
    not_before: LicenseInstant
    # 固定 expires_at 的字段类型边界，供构造与后续校验保持一致
    expires_at: LicenseInstant | None

    @model_validator(mode="after")
    def validate_scope_and_times(self) -> "LicensingPayload":
        """拒绝混淆社区/商业用途、重复组件及不合法时间窗口。"""
        # 社区默认策略无部署绑定，商业文件必须绑定一个部署。
        if self.kind == "community_policy":
            # 用 self.edition、self.deployment_id、self.expires_at 守住此处前置约束，不满足合法路径时立即拒绝继续
            if self.edition != "community" or self.deployment_id is not None or self.expires_at is not None:
                # 终止 validate_scope_and_times 此条失败路径，将异常交给调用方决定后续处理
                raise ValueError("invalid community policy scope")
        # 用 self.edition、self.deployment_id 守住此处前置约束，不满足合法路径时立即拒绝继续
        elif self.edition != "commercial" or self.deployment_id is None:
            # 终止 validate_scope_and_times 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid commercial license scope")
        # 集合不得依赖去重或输入转换改变被签名的权益语义。
        if len(set(self.components)) != len(self.components):
            # 终止 validate_scope_and_times 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("duplicate components")
        # 用 self.not_before、self.issued_at、self.expires_at 守住此处前置约束，不满足合法路径时立即拒绝继续
        if self.not_before < self.issued_at or (self.expires_at is not None and self.expires_at <= self.not_before):
            # 终止 validate_scope_and_times 此条失败路径，将异常交给调用方决定后续处理
            raise ValueError("invalid license time window")
        # 将 self 交还调用方，作为 validate_scope_and_times 的处理结果
        return self


class LicensingSignedDocument(BaseModel):
    """固定 Ed25519 的文件信封；payload/signature 是规范的 base64url。"""

    # 禁止 alg 降级、jku/jwk 等外部信任注入以及额外信封字段。
    model_config = ConfigDict(extra="forbid", frozen=True)
    # 固定 format 的字段类型边界，供构造与后续校验保持一致
    format: Literal["bustoken-license-v1"]
    # 固定 algorithm 的字段类型边界，供构造与后续校验保持一致
    algorithm: Literal["Ed25519"]
    # 经 Field 取得 key_id，供 licensing 后续步骤使用
    key_id: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,64}$")
    # 经 Field 取得 payload，供 licensing 后续步骤使用
    payload: str = Field(min_length=1, max_length=48000)
    # 经 Field 取得 signature，供 licensing 后续步骤使用
    signature: str = Field(min_length=1, max_length=128)


class LicensingDocumentInput(BaseModel):
    """管理入口接收完整文件文本；不接受客户端自报人数或解码后的权益。"""

    # 保留原始文本以便拒绝 JSON 重复键，并控制解码前的内存占用。
    model_config = ConfigDict(extra="forbid")
    # 经 Field 取得 document，供 licensing 后续步骤使用
    document: str = Field(min_length=1, max_length=64000)


class LicensingImportInput(LicensingDocumentInput):
    """提交管理员实际预览的完整文件及并发版本。"""

    # 预览摘要绑定旧状态、目标文件、社区策略与实时人数，避免导入审阅之外的变更。
    expected_version: int = Field(strict=True, ge=1)
    # 经 Field 取得 preview_hash，供 licensing 后续步骤使用
    preview_hash: str = Field(pattern=r"^[0-9a-f]{64}$")


class LicensingInstallationRead(BaseModel):
    """显式初始化部署后供签发者绑定授权使用的标识。"""

    # 无客户账号信息和任何私钥；数据库共享即视作同一部署。
    deployment_id: DeploymentId
    # 固定 installation_version 的字段类型边界，供构造与后续校验保持一致
    installation_version: int


class LicensingPreviewRead(BaseModel):
    """预览完整替换后的保留、新增、移除组件和人数上限。"""

    # 摘要由服务端计算，导入时再次验证，不能被客户端替代为默认同意。
    deployment_id: DeploymentId
    # 固定 installation_version 的字段类型边界，供构造与后续校验保持一致
    installation_version: int
    # 固定 license_id 的字段类型边界，供构造与后续校验保持一致
    license_id: str
    # 固定 revision 的字段类型边界，供构造与后续校验保持一致
    revision: int
    # 固定 document_digest 的字段类型边界，供构造与后续校验保持一致
    document_digest: str
    # 固定 previous_user_limit 的字段类型边界，供构造与后续校验保持一致
    previous_user_limit: int | None
    # 固定 authorized_user_limit 的字段类型边界，供构造与后续校验保持一致
    authorized_user_limit: int
    # 固定 user_count 的字段类型边界，供构造与后续校验保持一致
    user_count: int
    # 固定 user_limit_exceeded 的字段类型边界，供构造与后续校验保持一致
    user_limit_exceeded: bool
    # 固定 added_components 的字段类型边界，供构造与后续校验保持一致
    added_components: tuple[str, ...]
    # 固定 removed_components 的字段类型边界，供构造与后续校验保持一致
    removed_components: tuple[str, ...]
    # 固定 retained_components 的字段类型边界，供构造与后续校验保持一致
    retained_components: tuple[str, ...]
    # 固定 expires_at 的字段类型边界，供构造与后续校验保持一致
    expires_at: LicenseInstant | None
    # 保存 preview_hash 的阶段状态，供 licensing 后续判断与输出复用
    preview_hash: str = ""


class LicensingEnvelope[T](BaseModel):
    """沿用管理 API 的 code/message/data 响应格式并公开类型契约。"""

    # 成功消息复用既有国际化机制，不新增业务错误语义。
    code: int
    # 固定 message 的字段类型边界，供构造与后续校验保持一致
    message: str
    # 固定 data 的字段类型边界，供构造与后续校验保持一致
    data: T
