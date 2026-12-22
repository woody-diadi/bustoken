"""登记已确认的现有组件分级；授权权益仍必须从签名文件计算。"""

# 目录依赖平台只读契约，不接入现有角色 capabilities 或上游订阅。
from app.domains.platform.schemas.licensing import (
    LicensingCatalogRead,
    LicensingComponentRead,
    LicensingConditionalDependencyRead,
)


# 修订标识只追踪组件草案，不改变应用版本或正式许可。
CATALOG_REVISION = "2026-10-09-p1"

# 组件目录只描述功能分级，实际权益由签名授权决定。
COMPONENT_CATALOG: tuple[LicensingComponentRead, ...] = (
    # accounting/proxy_api 与 gateway_*：协议转发、SSE 和请求终态属于基础闭环。
    LicensingComponentRead(
        key="gateway.core",
        name="模型代理与请求闭环",
        description="现有模型协议、SSE、准入、路由执行、请求用量记录和异常恢复。",
        edition="community",
        dependencies=("supply.management", "governance.quota", "security.core"),
        protected_operations=("已接纳请求完成", "用量结算、释放与补偿", "网关恢复"),
    ),
    # supply 域包含现有供给、账号池、模型发现、本地推理与上游订阅。
    LicensingComponentRead(
        key="supply.management",
        name="供给、模型与路由管理",
        description="供应商、账号池、模型目录、路由配置、本地推理与供应商订阅产品。",
        edition="community",
        dependencies=("organization.management", "security.core"),
        protected_operations=("账号健康与模型同步", "上游订阅关账"),
    ),
    # governance 域的 Key、配额、项目和必要审批不依赖商业增强组件。
    LicensingComponentRead(
        key="governance.quota",
        name="Key 与额度治理",
        description="平台 Key、企业/部门/项目额度、发放回收、账本与既有业务审批执行。",
        edition="community",
        dependencies=("organization.management", "security.core"),
        protected_operations=("Key 撤销", "额度收尾与冲正", "已发起审批完成或取消"),
    ),
    # platform/users、roles、enterprises 和 governance 的组织对象沿用既有边界。
    LicensingComponentRead(
        key="organization.management",
        name="企业、成员与权限管理",
        description="现有企业、部门、项目、成员和内置/自定义角色，不新增跨组织汇总页面。",
        edition="community",
        protected_operations=("成员停用", "权限收缩", "本地管理员恢复"),
    ),
    # analytics/api 已有上期对比与趋势；没有另造一个增强分析业务模块。
    LicensingComponentRead(
        key="analytics.basic",
        name="基础用量与成本查询",
        description="现有总览、趋势、维度分解、上期对比、用量明细与人工导出。",
        edition="community",
        dependencies=("organization.management",),
        protected_operations=("历史用量查询", "历史数据人工导出"),
    ),
    # costing/accounting 的事实、计价和财务收尾不作为付费增强功能切断。
    LicensingComponentRead(
        key="costing.core",
        name="成本、计价与对账",
        description="QUOTA-EQ 价目、实际成本、预算、账单、结算、对账和订阅成本分摊。",
        edition="community",
        dependencies=("supply.management", "governance.quota"),
        protected_operations=("财务结算与补偿", "账单/对账历史读取", "历史财务导出"),
    ),
    # 本地认证、2FA、IP 边界和基础操作审计永远保留恢复通路。
    LicensingComponentRead(
        key="security.core",
        name="基础安全与审计",
        description="本地认证、2FA、租户/角色隔离、IP 白名单、基础操作审计与凭据保护。",
        edition="community",
        protected_operations=("本地登录和应急恢复", "会话及凭据撤销", "基础审计持续记录"),
    ),
    # 通知通道是共享基础设施，报表自动分发仅授权它自己的调用场景。
    LicensingComponentRead(
        key="platform.operations",
        name="系统运维、通知与恢复",
        description="系统配置、现有企业预警、通知通道、运行记录、存储归档与备份恢复工具。",
        edition="community",
        dependencies=("security.core",),
        protected_operations=("安全告警", "归档维护", "备份恢复", "历史记录导出"),
    ),
    # management/export-schedules、SLA schedule 模式和 background_runtime 的导出 pass。
    LicensingComponentRead(
        key="reports.delivery_automation",
        name="报表定时分发",
        description="现有用量/SLA 报表计划、周期生成、通知投递与报表计划投递测试。",
        edition="commercial",
        dependencies=("analytics.basic", "platform.operations"),
        # 普通用量报表不强制购买 SLA；选择 SLA 报表内容时要另有对应权益。
        conditional_dependencies=(LicensingConditionalDependencyRead(key="operations.sla", when="sla_report"),),
        protected_operations=("已有报表下载", "历史财务事实", "已接纳报表任务收尾"),
    ),
    # analytics/sla_api 与 sla_service 已有探测、运维分析和报告生成。
    LicensingComponentRead(
        key="operations.sla",
        name="SLA 运维工作台",
        description="现有 SLA 汇总、趋势、账号健康分析、主动探测和 SLA 报告生成。",
        edition="commercial",
        dependencies=("supply.management", "analytics.basic", "platform.operations"),
        # SLA 人工报告可以单独使用；定时发送需另含报表自动分发权益。
        conditional_dependencies=(
            LicensingConditionalDependencyRead(key="reports.delivery_automation", when="scheduled_delivery"),
        ),
        protected_operations=("基础账号健康轮询", "已有报告下载", "已接纳探测任务收尾"),
    ),
    # 请求内容审计与合规报告共用证据链；基础操作审计仍归 security.core。
    LicensingComponentRead(
        key="audit.compliance",
        name="请求内容审计与合规",
        description="现有请求内容审计、证据完整性校验、合规摘要和合规报告。",
        edition="commercial",
        dependencies=("security.core", "platform.operations"),
        protected_operations=("已有证据保全", "基础审计写入", "已有合规报告下载"),
    ),
    # auth 员工 SSO 只包含当前 OAuth2 实现，不宣称支持未来连接器。
    LicensingComponentRead(
        key="integrations.sso",
        name="员工 OAuth2 单点登录",
        description="现有 SSO 配置、员工身份绑定、OAuth2 登录与一次性 ticket 换取。",
        edition="commercial",
        dependencies=("organization.management", "security.core"),
        protected_operations=("本地管理员登录", "身份解绑与会话撤销"),
    ),
    # integrations/api 与 oa_offboarding 已有 OA 离职 webhook 及停用闭环。
    LicensingComponentRead(
        key="integrations.oa_offboarding",
        name="OA 离职联动",
        description="现有 OA 配置、离职 webhook、成员/Key 停用联动与处理记录。",
        edition="commercial",
        dependencies=("organization.management", "governance.quota", "security.core"),
        protected_operations=("手工成员/Key 停用", "已接纳离职事件收尾", "历史处理记录"),
    ),
    # approvals/templates 的自定义配置与现有必要审批执行分别登记。
    LicensingComponentRead(
        key="workflow.approval_templates",
        name="自定义审批模板",
        description="现有审批模板创建、编辑和工作流配置；不切断基础业务的必要审批。",
        edition="commercial",
        dependencies=("organization.management", "governance.quota"),
        protected_operations=("内置必要审批", "已有审批处理、取消与查询"),
    ),
    # branding/api 已有企业/平台品牌、资源发布、版本与域名管理。
    LicensingComponentRead(
        key="branding.customization",
        name="品牌与域名定制",
        description="现有平台/企业外观、品牌资源、版本发布回滚与品牌域名管理。",
        edition="commercial",
        dependencies=("organization.management", "platform.operations"),
        protected_operations=("默认品牌", "恢复默认外观", "已有品牌资源读取"),
    ),
    # content_safety/content_masking 已有遮罩、CEL、检测、预览与策略工作台。
    LicensingComponentRead(
        key="security.content_safety",
        name="内容安全治理",
        description="现有内容遮罩、CEL/检测规则、外部检测、策略预览发布和安全统计。",
        edition="commercial",
        dependencies=("security.core", "platform.operations"),
        protected_operations=("已有安全事件保全", "已接纳请求安全完成", "应急策略恢复"),
    ),
)


def get_component(key: str) -> LicensingComponentRead | None:
    """按精确能力键查找目录项；未知键及通配符返回 None。"""
    # 目录只说明已登记功能，不能把未知功能或版名解释成全功能集合。
    return next((component for component in COMPONENT_CATALOG if component.key == key), None)


def get_catalog() -> LicensingCatalogRead:
    """返回已确认目录，不把公共功能描述解释为客户的商业授权。"""
    # 快照仅含公共功能描述，不含客户数据、凭据或有效授权断言。
    return LicensingCatalogRead(catalog_revision=CATALOG_REVISION, components=COMPONENT_CATALOG)
