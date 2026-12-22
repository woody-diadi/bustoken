"""生成用户导入模板，并在有界内存中读取不可信的 XLSX 内容。"""

# 解析只接收固定列的文本，不执行公式、宏或外部引用。
from dataclasses import dataclass

# 装配 BytesIO 依赖，使 user_import_excel 使用标准接口完成其职责
from io import BytesIO

# 装配 Any 依赖，使 user_import_excel 使用标准接口完成其职责
from typing import Any

# 装配 ElementTree 依赖，使 user_import_excel 使用标准接口完成其职责
from xml.etree import ElementTree

# 装配 BadZipFile, ZipFile 依赖，使 user_import_excel 使用标准接口完成其职责
from zipfile import BadZipFile, ZipFile

# 装配 Workbook, load_workbook 依赖，使 user_import_excel 使用标准接口完成其职责
from openpyxl import Workbook, load_workbook

# 装配 Font, PatternFill 依赖，使 user_import_excel 使用标准接口完成其职责
from openpyxl.styles import Font, PatternFill

# 装配 InvalidFileException 依赖，使 user_import_excel 使用标准接口完成其职责
from openpyxl.utils.exceptions import InvalidFileException

# 装配 DataValidation 依赖，使 user_import_excel 使用标准接口完成其职责
from openpyxl.worksheet.datavalidation import DataValidation

# 依赖 pydantic 的正式接口处理输入结构和字段约束
from pydantic import ValidationError

# 复用共享边界 app.domains.platform.schemas.user，避免在本模块复制其规则
from app.domains.platform.schemas.user import UserCreateRequest


# 上传及解压大小分别限制，防止小压缩包扩大为无界工作簿。
MAX_FILE_BYTES = 2 * 1024 * 1024
# 保存 MAX_ROWS 的阶段状态，供 user_import_excel 后续判断与输出复用
MAX_ROWS = 200
# 保存 MAX_EXPANDED_BYTES 的阶段状态，供 user_import_excel 后续判断与输出复用
MAX_EXPANDED_BYTES = 16 * 1024 * 1024
# 为 user_import_excel 固定 COLUMNS 的成员与顺序，后续处理以此集合为边界
COLUMNS = ("username", "password", "email", "employee_no", "role", "department_code", "position")
# 为 user_import_excel 固定 CHINESE_HEADERS 的成员与顺序，后续处理以此集合为边界
CHINESE_HEADERS = ("用户名", "初始密码", "邮箱", "工号", "角色", "部门编码", "职位")
# openpyxl 在打开文件和延迟读取单元格时都可能拒绝损坏内容，统一返回文件错误。
WORKBOOK_ERRORS = (
    BadZipFile,
    InvalidFileException,
    ValueError,
    KeyError,
    OSError,
    RuntimeError,
    SyntaxError,
    TypeError,
    IndexError,
)


class ImportRejected(Exception):
    """携带安全的行级错误，不保存工作簿或明文密码。"""

    # 定义函数 __init__，接收 self, errors, code
    def __init__(self, errors: list[dict[str, Any]], code: str = "USER_IMPORT_REJECTED") -> None:
        # 异常文本仅保留稳定代码，日志不能获得单元格输入。
        super().__init__(code)
        # 保存 self.errors 的阶段状态，供 __init__ 后续判断与输出复用
        self.errors = errors
        # 保存 self.code 的阶段状态，供 __init__ 后续判断与输出复用
        self.code = code


@dataclass(frozen=True)
class ImportRow:
    """保留原始 Excel 行号，解析结果只在当前请求内使用。"""

    # 固定 number 的字段类型边界，供构造与后续校验保持一致
    number: int
    # 固定 user 的字段类型边界，供构造与后续校验保持一致
    user: UserCreateRequest
    # 固定 department_code 的字段类型边界，供构造与后续校验保持一致
    department_code: str | None


def row_error(number: int, field: str, code: str) -> dict[str, Any]:
    """只提供行号、字段与原因，不回显密码或整行资料。"""
    # 将 number、field、code 交还调用方，作为 row_error 的处理结果
    return {"row": number, "field": field, "code": code}


def make_user_template(roles: tuple[str, ...], *, language: str) -> bytes:
    """生成可直接填写的 Excel 模板，说明页不会被导入。"""
    # 经 Workbook 取得 workbook，供 make_user_template 后续步骤使用
    workbook = Workbook()
    # 保存 sheet 的阶段状态，供 make_user_template 后续判断与输出复用
    sheet = workbook.active
    # 核对 sheet 满足 make_user_template 的预期契约
    assert sheet is not None
    # 保存 sheet.title 的阶段状态，供 make_user_template 后续判断与输出复用
    sheet.title = "Users"
    # 经 language.startswith 取得 chinese，供 make_user_template 后续步骤使用
    chinese = language.startswith("zh")
    # 通过 sheet.append 维护 make_user_template 的阶段集合，使后续成员处理基于最新状态
    sheet.append(CHINESE_HEADERS if chinese else COLUMNS)
    # 身份字段与密码统一使用文本格式，保留工号/密码中的前导零。
    for index, column in enumerate("ABCDEFG"):
        # 保存 sheet.column_dimensions[column].width 的阶段状态，供 make_user_template 后续判断与输出复用
        sheet.column_dimensions[column].width = (24, 26, 30, 20, 26, 22, 24)[index]
        # 保存 header 的阶段状态，供 make_user_template 后续判断与输出复用
        header = sheet[f"{column}1"]
        # 经 Font 取得 header.font，供 make_user_template 后续步骤使用
        header.font = Font(bold=True, color="FFFFFF")
        # 经 PatternFill 取得 header.fill，供 make_user_template 后续步骤使用
        header.fill = PatternFill("solid", fgColor="176B65")
        # 逐轮处理 range、MAX_ROWS，使 make_user_template 按声明的范围推进
        for number in range(2, MAX_ROWS + 2):
            # 保存 sheet[f'{column}{number}'].number_format 的阶段状态，供 make_user_template 后续判断与输出复用
            sheet[f"{column}{number}"].number_format = "@"
    # 保存 sheet.freeze_panes 的阶段状态，供 make_user_template 后续判断与输出复用
    sheet.freeze_panes = "A2"
    # 列表只是录入辅助，服务端仍逐行按当前操作者权限检查角色。
    validation = DataValidation(type="list", formula1='"' + ",".join(roles) + '"', allow_blank=True)
    # 保存 validation.error 的阶段状态，供 make_user_template 后续判断与输出复用
    validation.error = "Select a permitted role."
    # 保存 validation.showErrorMessage 的阶段状态，供 make_user_template 后续判断与输出复用
    validation.showErrorMessage = True
    # 调用 sheet.add_data_validation 完成 make_user_template 此阶段的边界操作
    sheet.add_data_validation(validation)
    # 通过 validation.add 维护 make_user_template 的阶段集合，使后续成员处理基于最新状态
    validation.add(f"E2:E{MAX_ROWS + 1}")
    # 经 workbook.create_sheet 取得 instructions，供 make_user_template 后续步骤使用
    instructions = workbook.create_sheet("Instructions")
    # 保存 notes 的阶段状态，供 make_user_template 后续判断与输出复用
    notes = (
        [
            "用户批量导入说明",
            "只填写 Users 工作表。单次最多 200 人，文件不超过 2 MB，仅支持 .xlsx。",
            "用户名和初始密码必填。角色留空时使用下方第一个允许的角色。",
            "企业在导入窗口选择；企业主和部门管理员自动使用自己的企业。",
            "部门编码填写组织管理中的编码，不能填写部门 ID；部门管理员留空时使用自己的部门。",
            "员工及部门管理员必须归属部门；邮箱、工号、职位可留空。",
            "所有单元格按文本填写，禁止公式。请使用独立密码，导入后妥善删除含密码的文件。",
            "任一行失败则整批不写入，修正后重新上传；不会覆盖已有用户。",
            "允许的角色：" + ", ".join(roles),
        ]
        if chinese
        # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
        else [
            "User import instructions",
            "Fill only Users. Up to 200 users, 2 MB, .xlsx only.",
            "Username and initial password are required. Blank roles use the first permitted role below.",
            "Choose the enterprise in the dialog; scoped accounts inherit their own enterprise.",
            "Use department codes, not IDs. Department admins may leave this blank to use their own department.",
            "Employees and department admins need a department. Email, employee number and position are optional.",
            "Use text cells, never formulas. Use unique passwords and remove password files after import.",
            "Any invalid row rolls back the entire batch. Existing users are never overwritten.",
            "Permitted roles: " + ", ".join(roles),
        ]
    )
    # 保存 instructions.column_dimensions['A'].width 的阶段状态，供 make_user_template 后续判断与输出复用
    instructions.column_dimensions["A"].width = 120
    # 逐轮处理 notes，使 make_user_template 按声明的范围推进
    for note in notes:
        # 通过 instructions.append 维护 make_user_template 的阶段集合，使后续成员处理基于最新状态
        instructions.append([note])
    # 经 BytesIO 取得 output，供 make_user_template 后续步骤使用
    output = BytesIO()
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 调用 workbook.save 完成 make_user_template 此阶段的边界操作
        workbook.save(output)
        # 将 output.getvalue 交还调用方，作为 make_user_template 的处理结果
        return output.getvalue()
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 workbook.close 的资源收尾，避免 make_user_template 结束后继续占用该资源
        workbook.close()


def read_user_workbook(content: bytes, *, default_role: str) -> list[ImportRow]:
    """读取固定模板，拒绝超限、错误表头、公式与无效字段。"""
    # 用 MAX_FILE_BYTES、len、content 守住此处前置约束，不满足合法路径时立即拒绝继续
    if len(content) > MAX_FILE_BYTES:
        # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
        raise ImportRejected([], "USER_IMPORT_TOO_LARGE")
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 在 openpyxl 读取前检查整个归档；异常统一转换，解析器细节不返回客户端。
        with ZipFile(BytesIO(content)) as archive:
            # 经 archive.infolist 取得 entries，供 read_user_workbook 后续步骤使用
            entries = archive.infolist()
            # 用 MAX_EXPANDED_BYTES、len、entries、sum、item.file_size 守住此处前置约束，不满足合法路径时立即拒绝继续
            if len(entries) > 1000 or sum(item.file_size for item in entries) > MAX_EXPANDED_BYTES:
                # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
                raise ImportRejected([], "USER_IMPORT_TOO_LARGE")
            # 逐轮处理 entries，使 read_user_workbook 按声明的范围推进
            for item in entries:
                # 用 item.flag_bits、item.filename.lower(…).endswith、item.filename.low… 守住此处前置约束，不满足合法路径时立即拒绝继续
                if item.flag_bits & 1 or item.filename.lower().endswith("vbaproject.bin"):
                    # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
                    raise ImportRejected([], "USER_IMPORT_INVALID_FILE")
                # 依据 item.filename.endswith 区分处理路径，保证 read_user_workbook 只执行适用分支
                if item.filename.endswith(".xml"):
                    # 保存 xml 的本次读取快照，后续校验以同一份输入为准
                    xml = archive.read(item)
                    # 用 xml.upper 守住此处前置约束，不满足合法路径时立即拒绝继续
                    if b"<!DOCTYPE" in xml.upper() or b"<!ENTITY" in xml.upper():
                        # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
                        raise ImportRejected([], "USER_IMPORT_INVALID_FILE")
                    # 依据 item.filename.startswith 区分处理路径，保证 read_user_workbook 只执行适用分支
                    if item.filename.startswith("xl/worksheets/"):
                        # 检查实际行号，伪造的 dimension 不能把扫描上限以外的用户静默截掉。
                        for row in ElementTree.fromstring(xml).iter(
                            "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}row"
                        ):
                            # 用 int、row.get 守住此处前置约束，不满足合法路径时立即拒绝继续
                            if int(row.get("r", "0")) > 1002:
                                # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
                                raise ImportRejected([], "USER_IMPORT_TOO_LARGE")
        # 经 load_workbook 取得 workbook，供 read_user_workbook 后续步骤使用
        workbook = load_workbook(BytesIO(content), read_only=True, data_only=False, keep_links=False)
    # 捕获此处列出的异常，按该分支的规则处理失败
    except ImportRejected:
        # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
        raise
    # 捕获此处列出的异常，按该分支的规则处理失败
    except WORKBOOK_ERRORS as exc:
        # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
        raise ImportRejected([], "USER_IMPORT_INVALID_FILE") from exc
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 用 workbook.sheetnames 守住此处前置约束，不满足合法路径时立即拒绝继续
        if "Users" not in workbook.sheetnames:
            # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected([], "USER_IMPORT_HEADERS")
        # 保存 sheet 的阶段状态，供 read_user_workbook 后续判断与输出复用
        sheet = workbook["Users"]
        # 不信任 XLSX 的维度声明，有限扫描后按实际非空行数做第二道限制。
        if (sheet.max_row or 0) > 1002 or (sheet.max_column or 0) > len(COLUMNS):
            # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected([], "USER_IMPORT_TOO_LARGE")
        # 经 sheet.iter_rows 取得 rows，供 read_user_workbook 后续步骤使用
        rows = sheet.iter_rows(max_row=1002, max_col=len(COLUMNS))
        # 经 tuple 取得 headers，供 read_user_workbook 后续步骤使用
        headers = tuple(str(cell.value or "").strip() for cell in next(rows))
        # 用 headers、COLUMNS、CHINESE_HEADERS 守住此处前置约束，不满足合法路径时立即拒绝继续
        if headers not in (COLUMNS, CHINESE_HEADERS):
            # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected([], "USER_IMPORT_HEADERS")
        # 为 read_user_workbook 固定 result 的成员与顺序，后续处理以此集合为边界
        result: list[ImportRow] = []
        # 为 read_user_workbook 固定 errors 的成员与顺序，后续处理以此集合为边界
        errors: list[dict[str, Any]] = []
        # 保存 nonempty 的阶段状态，供 read_user_workbook 后续判断与输出复用
        nonempty = 0
        # 逐轮处理 enumerate、rows，使 read_user_workbook 按声明的范围推进
        for number, cells in enumerate(rows, start=2):
            # 依据 all、cell、cells、cell.value 区分处理路径，保证 read_user_workbook 只执行适用分支
            if all(cell.value is None or cell.value == "" for cell in cells):
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 推进 nonempty 的累计状态，让后续判定包含本轮处理结果
            nonempty += 1
            # 用 nonempty、MAX_ROWS 守住此处前置约束，不满足合法路径时立即拒绝继续
            if nonempty > MAX_ROWS:
                # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
                raise ImportRejected([], "USER_IMPORT_TOO_MANY_ROWS")
            # 禁止公式和自动数值转换，不能把 00123 误存成 123，也不回显问题单元格。
            invalid = [
                COLUMNS[i]
                for i, cell in enumerate(cells)
                if cell.data_type == "f" or (cell.value is not None and not isinstance(cell.value, str))
            ]
            # 依据 invalid 区分处理路径，保证 read_user_workbook 只执行适用分支
            if invalid:
                # 通过 errors.extend 维护 read_user_workbook 的阶段集合，使后续成员处理基于最新状态
                errors.extend(row_error(number, name, "USER_IMPORT_TEXT_REQUIRED") for name in invalid)
                # 跳过本轮剩余步骤，继续处理下一个循环成员
                continue
            # 按此处筛选与映射规则准备 values，限定后续处理的数据范围
            values = {name: cell.value for name, cell in zip(COLUMNS, cells, strict=True)}
            # 保存 department_code 的阶段状态，供 read_user_workbook 后续判断与输出复用
            department_code = str(values.pop("department_code") or "").strip() or None
            # 密码原样保留；其他身份文本去两端空白，与人工录入保持可预期的一致性。
            for name in COLUMNS:
                # 依据 name、isinstance、str、values.get 区分处理路径，保证 read_user_workbook 只执行适用分支
                if name not in ("password", "department_code") and isinstance(values.get(name), str):
                    # 经 values[索引].strip 取得 values[name]，供 read_user_workbook 后续步骤使用
                    values[name] = values[name].strip()
            # 保存 values['role'] 的阶段状态，供 read_user_workbook 后续判断与输出复用
            values["role"] = values.get("role") or default_role
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # 恢复 user 的结构化输入，后续逻辑只处理解析后的数据形状
                user = UserCreateRequest.model_validate(values)
                # 依据 len、user.password、user.password.strip 区分处理路径，保证 read_user_workbook 只执行适用分支
                if len(user.password) < 6 or not user.password.strip():
                    # 通过 errors.append 维护 read_user_workbook 的阶段集合，使后续成员处理基于最新状态
                    errors.append(row_error(number, "password", "USER_IMPORT_PASSWORD"))
                # 依据 user.email、len 区分处理路径，保证 read_user_workbook 只执行适用分支
                elif user.email and len(user.email) > 128:
                    # 通过 errors.append 维护 read_user_workbook 的阶段集合，使后续成员处理基于最新状态
                    errors.append(row_error(number, "email", "USER_IMPORT_FIELD_INVALID"))
                # 依据 department_code、len 区分处理路径，保证 read_user_workbook 只执行适用分支
                elif department_code and len(department_code) > 64:
                    # 通过 errors.append 维护 read_user_workbook 的阶段集合，使后续成员处理基于最新状态
                    errors.append(row_error(number, "department_code", "USER_IMPORT_FIELD_INVALID"))
                # 前面的条件未命中，或受保护步骤正常完成时，执行此分支
                else:
                    # 通过 result.append 维护 read_user_workbook 的阶段集合，使后续成员处理基于最新状态
                    result.append(ImportRow(number, user, department_code))
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ValidationError as exc:
                # Pydantic 的 input/ctx 可能含密码，只保留固定字段名。
                errors.extend(
                    row_error(number, str(item["loc"][0]), "USER_IMPORT_FIELD_INVALID") for item in exc.errors()
                )
        # 用 errors 守住此处前置约束，不满足合法路径时立即拒绝继续
        if errors:
            # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected(errors)
        # 用 result 守住此处前置约束，不满足合法路径时立即拒绝继续
        if not result:
            # 终止 read_user_workbook 此条失败路径，将异常交给调用方决定后续处理
            raise ImportRejected([], "USER_IMPORT_EMPTY")
        # 将 result 交还调用方，作为 read_user_workbook 的处理结果
        return result
    # 捕获此处列出的异常，按该分支的规则处理失败
    except WORKBOOK_ERRORS as exc:
        # 只转换已知文件解析错误；业务拒绝和程序错误继续保留自己的语义。
        raise ImportRejected([], "USER_IMPORT_INVALID_FILE") from exc
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 workbook.close 的资源收尾，避免 read_user_workbook 结束后继续占用该资源
        workbook.close()
