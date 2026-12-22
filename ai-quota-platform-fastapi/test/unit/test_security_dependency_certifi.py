"""离线验证 HTTPX 默认信任库撤销受影响 emSign 根且保留正常 TLS 校验。"""

# 装配 hashlib 依赖，使 test_security_dependency_certifi 使用标准接口完成其职责
import hashlib

# 装配 os 依赖，使 test_security_dependency_certifi 使用标准接口完成其职责
import os

# 装配 ssl 依赖，使 test_security_dependency_certifi 使用标准接口完成其职责
import ssl

# 装配 unittest 依赖，使 test_security_dependency_certifi 使用标准接口完成其职责
import unittest

# 装配 patch 依赖，使 test_security_dependency_certifi 使用标准接口完成其职责
from unittest.mock import patch

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx


# 指纹为官方 certifi 2026.07.22 cacert.pem 中证书 DER 的 SHA-256，
# 不是证书名称匹配，也不依赖运行环境中 certifi 的版本字符串。
# https://github.com/certifi/python-certifi/blob/2026.07.22/certifi/cacert.pem
# 2026.10.19 保留 G1/C1/C3，移除 G3，避免错误地撤销全部 emSign 根：
# https://github.com/certifi/python-certifi/commit/662df63d7906df66f1f07c0751a3dfe9da14d914
_DISTRUSTED_G3_SHA256 = (
    "86a1ecba089c4a8d3bbe2734c612ba341d813e043cf9e8a862cd5c57a36bbe6b"
)
# 为 security_dependency_certifi 准备 _UNAFFECTED_ROOT_SHA256 场景数据
_UNAFFECTED_ROOT_SHA256 = {
    "emSign Root CA - G1":
        "40f6af0346a99aa1cd1d555a4e9cce62c7f9634603ee406615833dc8c8d00367",
    "emSign Root CA - C1":
        "125609aa301da0a249b97a8239cb6a34216f44dcac9f3954b14292f2e8c8608f",
    "emSign ECC Root CA - C3":
        "bc4d809b15189d78db3e1d8cf4f9726a795da1643ca5f1358e1ddb0edc0d7eb3",
}


class CertifiDefaultTrustTests(unittest.TestCase):
    """检查真实默认 SSLContext；不发请求、不替换证书加载实现。"""

    # 定义函数 setUp，接收 self
    def setUp(self) -> None:
        # 排除宿主机自定义信任库，确保运行的是 HTTPX 默认 certifi 分支。
        environment = {
            key: value for key, value in os.environ.items()
            if key not in {"SSL_CERT_FILE", "SSL_CERT_DIR"}
        }
        # 把资源使用限定在 patch.dict(os.environ, environment, clear=True) 内，退出时交还上下文管理器收尾
        with patch.dict(os.environ, environment, clear=True):
            # 为 setUp 准备 self.context 场景数据
            self.context = httpx.create_ssl_context()
        # 按此处筛选与映射规则准备 self.trusted_fingerprints，限定后续处理的数据范围
        self.trusted_fingerprints = {
            hashlib.sha256(der).hexdigest()
            for der in self.context.get_ca_certs(binary_form=True)
        }

    def test_distrusted_emsign_g3_is_not_a_trust_anchor(self) -> None:
        """旧依赖必须失败，防止回滚依赖后重新信任受影响证书链。"""
        # 调用 self.assertFalse 完成 test_distrusted_emsign_g3_is_not_a_trust_anchor 此阶段的边界操作
        self.assertFalse(
            _DISTRUSTED_G3_SHA256 in self.trusted_fingerprints,
            "HTTPX 默认信任库仍包含已撤信的 emSign ECC Root CA - G3",
        )

    def test_unaffected_emsign_roots_remain_trusted(self) -> None:
        """撤信不能靠清空信任库或删除全部同品牌根来通过。"""
        # 逐轮处理 _UNAFFECTED_ROOT_SHA256.items，使 test_unaffected_emsign_roots_remain_trusted 按声明的范围推进
        for name, fingerprint in _UNAFFECTED_ROOT_SHA256.items():
            # 把资源使用限定在 self.subTest(root=name) 内，退出时交还上下文管理器收尾
            with self.subTest(root=name):
                # 调用 self.assertTrue 完成 test_unaffected_emsign_roots_remain_trusted 此阶段的边界操作
                self.assertTrue(
                    fingerprint in self.trusted_fingerprints,
                    f"HTTPX 默认信任库缺少未受影响根 {name}",
                )

    def test_default_tls_keeps_certificate_and_hostname_verification(self) -> None:
        """依赖修复不能通过关闭证书或主机名校验达成。"""
        # 调用 self.assertEqual 完成 test_default_tls_keeps_certificate_and_hostname_verification 此阶段的边界操作
        self.assertEqual(self.context.verify_mode, ssl.CERT_REQUIRED)
        # 调用 self.assertTrue 完成 test_default_tls_keeps_certificate_and_hostname_verification 此阶段的边界操作
        self.assertTrue(self.context.check_hostname)


# 依据 __name__ 区分处理路径，保证 test_security_dependency_certifi 只执行适用分支
if __name__ == "__main__":
    # 调用 unittest.main 完成 test_security_dependency_certifi 此阶段的边界操作
    unittest.main()
