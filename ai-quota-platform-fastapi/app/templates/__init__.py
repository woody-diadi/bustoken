"""
模板管理模块。

提供报表模板和邮件模板的管理功能。
"""

# 模块说明：实现 __init__ 的职责、边界和可观察行为。

# 模板资源通过本地路径解析，不需要可空类型兼容导入。
from pathlib import Path


# 模板目录路径
TEMPLATES_DIR = Path(__file__).parent
# 准备 EMAIL_TEMPLATES_DIR，作为当前流程的中间状态或输出数据。
EMAIL_TEMPLATES_DIR = TEMPLATES_DIR / "email"
# 准备 EXCEL_TEMPLATES_DIR，作为当前流程的中间状态或输出数据。
EXCEL_TEMPLATES_DIR = TEMPLATES_DIR / "excel"
# 准备 CSV_TEMPLATES_DIR，作为当前流程的中间状态或输出数据。
CSV_TEMPLATES_DIR = TEMPLATES_DIR / "csv"

# 默认品牌配置
DEFAULT_BRAND = {
    "company_name": "AI 额度平台",
    "logo_url": None,
    "copyright_text": None,
}


# 业务意图：获取企业的品牌配置，用于邮件模板渲染
async def get_brand_config_for_enterprise(enterprise_id: int) -> dict:
    """获取企业的品牌配置，用于邮件模板渲染

    参数:
        enterprise_id: 企业ID

    返回:
        品牌配置字典，包含 company_name, logo_url, copyright_text
    """

    # 复用共享边界 app.core.database，避免在本模块复制其规则
    from app.core.database import async_session

    # 复用共享边界 app.domains.platform.services.branding，避免在本模块复制其规则
    from app.domains.platform.services.branding import resolve_public_brand

    # 包裹可能失败的操作，统一执行异常转换、回滚或清理。
    try:
        # 在受控上下文中执行操作，退出时自动释放或提交资源。
        async with async_session() as session:
            # 调用 resolve_public_brand 获取 brand，供后续业务分支继续处理。
            brand = await resolve_public_brand(session, enterprise_id=enterprise_id)
            # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
            return {
                "company_name": brand["display_name"],
                "logo_url": brand["logo_url"],
                "copyright_text": brand["copyright_text"],
                "primary_color": brand["primary_color"],
                "support_url": brand["support_url"],
            }
    # 捕获当前阶段的失败并按统一错误语义向上层传递。
    except Exception:
        # 执行当前业务语句，保持流程状态和副作用可追踪。
        pass

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return DEFAULT_BRAND.copy()


# 业务意图：获取邮件模板内容
def get_email_template(template_name: str) -> str | None:
    """获取邮件模板内容

    参数:
        template_name: 模板文件名（不含扩展名）

    返回:
        模板内容字符串，如果不存在返回 None
    """
    # 准备 template_path，作为当前流程的中间状态或输出数据。
    template_path = EMAIL_TEMPLATES_DIR / f"{template_name}.html"
    # 根据 template_path.exists() 选择对应业务分支。
    if template_path.exists():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return template_path.read_text(encoding="utf-8")
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：获取Excel模板文件路径
def get_excel_template_path(template_name: str) -> Path | None:
    """获取Excel模板文件路径

    参数:
        template_name: 模板文件名（不含扩展名）

    返回:
        模板文件路径，如果不存在返回 None
    """
    # 准备 template_path，作为当前流程的中间状态或输出数据。
    template_path = EXCEL_TEMPLATES_DIR / f"{template_name}.xlsx"
    # 根据 template_path.exists() 选择对应业务分支。
    if template_path.exists():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return template_path
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：获取CSV模板文件路径
def get_csv_template_path(template_name: str) -> Path | None:
    """获取CSV模板文件路径

    参数:
        template_name: 模板文件名（不含扩展名）

    返回:
        模板文件路径，如果不存在返回 None
    """
    # 准备 template_path，作为当前流程的中间状态或输出数据。
    template_path = CSV_TEMPLATES_DIR / f"{template_name}.csv"
    # 根据 template_path.exists() 选择对应业务分支。
    if template_path.exists():
        # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
        return template_path
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return None


# 业务意图：列出所有可用模板
def list_templates() -> dict:
    """列出所有可用模板

    返回:
        按类型分类的模板列表
    """
    # 准备 templates，作为当前流程的中间状态或输出数据。
    templates: dict[str, list[str]] = {"email": [], "excel": [], "csv": []}

    # 邮件模板
    if EMAIL_TEMPLATES_DIR.exists():
        # 准备 templates['email']，作为当前流程的中间状态或输出数据。
        templates["email"] = [f.stem for f in EMAIL_TEMPLATES_DIR.glob("*.html")]

    # Excel模板
    if EXCEL_TEMPLATES_DIR.exists():
        # 准备 templates['excel']，作为当前流程的中间状态或输出数据。
        templates["excel"] = [f.stem for f in EXCEL_TEMPLATES_DIR.glob("*.xlsx")]

    # CSV模板
    if CSV_TEMPLATES_DIR.exists():
        # 准备 templates['csv']，作为当前流程的中间状态或输出数据。
        templates["csv"] = [f.stem for f in CSV_TEMPLATES_DIR.glob("*.csv")]

    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return templates
