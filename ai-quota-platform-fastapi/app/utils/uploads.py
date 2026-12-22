"""Shared bounded upload reads and multipart ownership for upload routes."""

# Keep transport limits independent of image validation and content safety policy.
from collections.abc import Callable, Coroutine

# 装配 Any 依赖，使 uploads 使用标准接口完成其职责
from typing import Any

# 装配 anyio 依赖，使 uploads 使用标准接口完成其职责
import anyio

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi import Request

# 依赖 fastapi 的正式接口处理请求输入、依赖和 HTTP 错误
from fastapi.routing import APIRoute

# 装配 FormData, UploadFile 依赖，使 uploads 使用标准接口完成其职责
from starlette.datastructures import FormData, UploadFile

# 装配 MultiPartException, MultiPartParser 依赖，使 uploads 使用标准接口完成其职责
from starlette.formparsers import MultiPartException, MultiPartParser

# 装配 Response 依赖，使 uploads 使用标准接口完成其职责
from starlette.responses import Response

# 复用共享边界 app.core.request_body，避免在本模块复制其规则
from app.core.request_body import InputBoundaryError, input_error_response


async def read_upload_bytes(file: UploadFile, max_bytes: int) -> bytes:
    """Read at most the limit plus one byte and close the upload on every exit."""
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # Parser size is only an early hint; actual bytes remain authoritative.
        if file.size is not None and file.size > max_bytes:
            # 终止 read_upload_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise InputBoundaryError("REQUEST_FILE_TOO_LARGE", 413, max_bytes=max_bytes)
        # 保存 payload 的本次读取快照，后续校验以同一份输入为准
        payload = await file.read(max_bytes + 1)
        # 用 max_bytes、len、payload 守住此处前置约束，不满足合法路径时立即拒绝继续
        if len(payload) > max_bytes:
            # 终止 read_upload_bytes 此条失败路径，将异常交给调用方决定后续处理
            raise InputBoundaryError("REQUEST_FILE_TOO_LARGE", 413, max_bytes=max_bytes)
        # 将 payload 交还调用方，作为 read_upload_bytes 的处理结果
        return payload
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # Cancelled readers must not leave spooled files open until garbage collection.
        with anyio.CancelScope(shield=True):
            # 完成 file.close 的资源收尾，避免 read_upload_bytes 结束后继续占用该资源
            await file.close()


class _OwnedMultipartParser(MultiPartParser):
    """Extend framework cleanup to cancellation and incomplete multipart bodies."""

    def on_part_data(self, data: bytes, start: int, end: int) -> None:
        """Limit text fields before appending them, independent of framework defaults."""
        # File bytes are covered by the outer total-body budget and the per-file reader.
        if self._current_part.file is None and len(self._current_part.data) + end - start > 64 * 1024:
            # 终止 on_part_data 此条失败路径，将异常交给调用方决定后续处理
            raise MultiPartException("Multipart field exceeds 64 KiB")
        # 调用 super(…).on_part_data 完成 on_part_data 此阶段的边界操作
        super().on_part_data(data, start, end)

    def on_end(self) -> None:
        """Record the closing boundary; EOF alone does not complete an upload."""
        # python-multipart finalize() does not reject every truncated document.
        self.complete = True
        # 调用 super(…).on_end 完成 on_end 此阶段的边界操作
        super().on_end()

    async def parse(self) -> FormData:
        """Close every parser-created temporary on all failures, including cancel."""
        # 每次解析都必须重新观察到完整结束边界。
        self.complete = False
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # Framework callbacks enforce one file, bounded fields and field sizes.
            try:
                # 异步调用完成后保留 form，供 parse 后续步骤使用
                form = await super().parse()
            # 捕获此处列出的异常，按该分支的规则处理失败
            except ValueError as exc:
                # 终止 parse 此条失败路径，将异常交给调用方决定后续处理
                raise MultiPartException("Invalid multipart body") from exc
            # 用 self.complete 守住此处前置约束，不满足合法路径时立即拒绝继续
            if not self.complete:
                # 终止 parse 此条失败路径，将异常交给调用方决定后续处理
                raise MultiPartException("Incomplete multipart body")
            # 将 form 交还调用方，作为 parse 的处理结果
            return form
        # 捕获此处列出的异常，按该分支的规则处理失败
        except BaseException:
            # Starlette only closes these on MultiPartException; cancellation also owns them.
            for temporary in self._files_to_close_on_error:
                # 完成 temporary.close 的资源收尾，避免 parse 结束后继续占用该资源
                temporary.close()
            # 终止 parse 此条失败路径，将异常交给调用方决定后续处理
            raise


class BoundedUploadRoute(APIRoute):
    """Parse upload forms once with strict counts and deterministic ownership."""

    def get_route_handler(self) -> Callable[[Request], Coroutine[Any, Any, Response]]:
        """Wrap the existing FastAPI handler without changing its File/Form schema."""
        # 保留 FastAPI 生成的依赖、响应和参数校验处理器。
        original = super().get_route_handler()

        async def handle(request: Request) -> Response:
            """Limit multipart metadata and close uploads on dependency/endpoint errors."""
            # JSON and non-upload routes retain FastAPI's normal schema handling.
            media_type = request.headers.get("content-type", "").split(";", 1)[0].strip().lower()
            # 根据 media_type 识别可提前完成的路径，避免继续执行后续步骤
            if media_type != "multipart/form-data":
                # 将 original、request 交还调用方，作为 handle 的处理结果
                return await original(request)
            # 保存 form 的阶段状态，供 handle 后续判断与输出复用
            form: FormData | None = None
            # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
            try:
                # These endpoints accept one file and at most seven application fields.
                parser = _OwnedMultipartParser(request.headers, request.stream(), max_files=1, max_fields=16)
                # 异步调用完成后保留 form，供 handle 后续步骤使用
                form = await parser.parse()
                # FastAPI uses this same Request; reuse the parsed form instead of rereading.
                request._form = form
                # 将 original、request 交还调用方，作为 handle 的处理结果
                return await original(request)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except InputBoundaryError as exc:
                # 将 input_error_response、request、exc 交还调用方，作为 handle 的处理结果
                return input_error_response(request, exc)
            # 捕获此处列出的异常，按该分支的规则处理失败
            except MultiPartException:
                # Do not expose client-controlled parser messages or map malformed input to 500.
                return input_error_response(request, InputBoundaryError("REQUEST_MULTIPART_INVALID", 400))
            # 无论前面成功或失败，均执行此处的最终收尾
            finally:
                # 依据 form 区分处理路径，保证 handle 只执行适用分支
                if form is not None:
                    # 把资源使用限定在 anyio.CancelScope(shield=True) 内，退出时交还上下文管理器收尾
                    with anyio.CancelScope(shield=True):
                        # 完成 form.close 的资源收尾，避免 handle 结束后继续占用该资源
                        await form.close()

        # 将 handle 交还调用方，作为 get_route_handler 的处理结果
        return handle
