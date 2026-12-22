"""
============================================
数据库查询工具模块
============================================

提供数据库查询相关的工具函数，包括 LIKE 查询通配符转义等功能。

主要功能：
    - LIKE 查询通配符转义：防止用户输入被用于 LIKE 查询时被绕过

使用方式：
    from app.utils.db_utils import escape_like
    safe_pattern = escape_like(user_input)
    query = select(Model).where(Model.name.like(f"%{safe_pattern}%"))
"""

# 模块说明：实现 db_utils 的职责、边界和可观察行为。


# 业务意图：转义 LIKE 查询中的通配符。
def escape_like(value: str) -> str:
    """
    转义 LIKE 查询中的通配符。

    将用户输入中的 % 和 _ 字符进行转义，防止 LIKE 查询被绕过。
    同时转义反斜杠字符，确保转义本身的正确性。

    Args:
        value: 需要转义的字符串

    Returns:
        str: 转义后的字符串，可安全用于 LIKE 查询

    示例:
        >>> escape_like('test%value')
        'test\\\\%value'
        >>> escape_like('test_value')
        'test\\\\_value'
    """
    # 返回当前分支结果，保持调用方对成功与失败语义的判断一致。
    return value.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
