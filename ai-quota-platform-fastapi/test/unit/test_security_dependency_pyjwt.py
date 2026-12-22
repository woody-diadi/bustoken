"""Regression contracts for the reviewed PyJWT security baseline."""

# 装配 base64 依赖，使 test_security_dependency_pyjwt 使用标准接口完成其职责
import base64

# 装配 UTC, datetime, timedelta 依赖，使 test_security_dependency_pyjwt 使用标准接口完成其职责
from datetime import UTC, datetime, timedelta

# 装配 json 依赖，使 test_security_dependency_pyjwt 使用标准接口完成其职责
import json

# 装配 unittest 依赖，使 test_security_dependency_pyjwt 使用标准接口完成其职责
import unittest

# 装配 patch 依赖，使 test_security_dependency_pyjwt 使用标准接口完成其职责
from unittest.mock import patch

# 依赖 cryptography 的正式接口处理加密材料与真实性校验
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

# 依赖 jwt 的正式接口处理登录令牌的签名和载荷
import jwt


class PyJWTSecurityDependencyTests(unittest.TestCase):
    """Keep normal JWT verification and both 2.15.0 security fixes covered."""

    # 为 security_dependency_pyjwt 准备 signing_key 场景数据
    signing_key = "test-only-pyjwt-dependency-regression-key"

    @staticmethod
    def recursive_payload_token() -> str:
        """Exceed both Python and C JSON parser recursion limits without mutating them."""

        # 定义函数 encode，接收 value
        def encode(value: bytes) -> str:
            # 将 base64.urlsafe_b64encode(…).rstrip(…).decode、base64.u… 交还调用方，作为 encode 的处理结果
            return base64.urlsafe_b64encode(value).rstrip(b"=").decode("ascii")

        # 为 recursive_payload_token 准备 depth 场景数据
        depth = 20_000
        # 为 recursive_payload_token 准备 header 场景数据
        header = encode(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
        # 为 recursive_payload_token 准备 payload 场景数据
        payload = encode(b"[" * depth + b"]" * depth)
        # 将 header、payload、encode 交还调用方，作为 recursive_payload_token 的处理结果
        return f"{header}.{payload}.{encode(b'forged-signature')}"

    # 验证 valid_signed_token_keeps_claim_verification 场景，使用独立测试输入和断言
    def test_valid_signed_token_keeps_claim_verification(self) -> None:
        # 经 jwt.encode 得到 token，保持认证材料在既有转换边界内流转
        token = jwt.encode(
            {"sub": "dependency-regression", "exp": datetime.now(UTC) + timedelta(minutes=5)},
            self.signing_key,
            algorithm="HS256",
        )
        # 为 valid_signed_token_keeps_claim_verification 准备 claims 场景数据
        claims = jwt.decode(token, self.signing_key, algorithms=["HS256"], options={"require": ["sub", "exp"]})
        # 调用 self.assertEqual 完成 test_valid_signed_token_keeps_claim_verification 此阶段的边界操作
        self.assertEqual(claims["sub"], "dependency-regression")

    # 验证 invalid_signature_is_rejected 场景，使用独立测试输入和断言
    def test_invalid_signature_is_rejected(self) -> None:
        # 经 jwt.encode 得到 token，保持认证材料在既有转换边界内流转
        token = jwt.encode({"sub": "dependency-regression"}, self.signing_key, algorithm="HS256")
        # 把资源使用限定在 self.assertRaises(jwt.InvalidSignatureError) 内，退出时交还上下文管理器收尾
        with self.assertRaises(jwt.InvalidSignatureError):
            # 调用 jwt.decode 完成 test_invalid_signature_is_rejected 此阶段的边界操作
            jwt.decode(token, "different-test-only-verification-key", algorithms=["HS256"])

    # 验证 expired_signed_token_is_rejected 场景，使用独立测试输入和断言
    def test_expired_signed_token_is_rejected(self) -> None:
        # 经 jwt.encode 得到 token，保持认证材料在既有转换边界内流转
        token = jwt.encode(
            {"sub": "dependency-regression", "exp": datetime.now(UTC) - timedelta(minutes=5)},
            self.signing_key,
            algorithm="HS256",
        )
        # 把资源使用限定在 self.assertRaises(jwt.ExpiredSignatureError) 内，退出时交还上下文管理器收尾
        with self.assertRaises(jwt.ExpiredSignatureError):
            # 调用 jwt.decode 完成 test_expired_signed_token_is_rejected 此阶段的边界操作
            jwt.decode(token, self.signing_key, algorithms=["HS256"])

    # 验证 recursive_unverified_payload_raises_decode_error 场景，使用独立测试输入和断言
    def test_recursive_unverified_payload_raises_decode_error(self) -> None:
        # GHSA-42vr-xj54-vc7v: parser failures must stay inside PyJWT's error contract.
        with self.assertRaises(jwt.DecodeError):
            # 调用 jwt.decode 完成 test_recursive_unverified_payload_raises_decode_error 此阶段的边界操作
            jwt.decode(self.recursive_payload_token(), options={"verify_signature": False})

    # 验证 recursive_jwks_payload_is_rejected_before_key_lookup 场景，使用独立测试输入和断言
    def test_recursive_jwks_payload_is_rejected_before_key_lookup(self) -> None:
        # 为 recursive_jwks_payload_is_rejected_before_key_lookup 准备 client 场景数据
        client = jwt.PyJWKClient("https://unused.example.invalid/jwks")
        # 把资源使用限定在 patch.object(client, 'get_signing_key'), self.assertRaises(jwt.DecodeError) 内，退出时交还上下文管理器收尾
        with patch.object(client, "get_signing_key") as key_lookup, self.assertRaises(jwt.DecodeError):
            # 调用 client.get_signing_key_from_jwt 完成 test_recursive_jwks_payload_is_rejected_before_key_lookup 此阶段的边界操作
            client.get_signing_key_from_jwt(self.recursive_payload_token())
        # 核对 recursive_jwks_payload_is_rejected_before_key_lookup 的调用或失败契约，防止仅返回成功而漏验副作用
        key_lookup.assert_not_called()

    # 验证 consistent_okp_private_jwk_still_round_trips 场景，使用独立测试输入和断言
    def test_consistent_okp_private_jwk_still_round_trips(self) -> None:
        # Fixed test-only key bytes are never used outside this offline regression.
        key = Ed25519PrivateKey.from_private_bytes(b"\x01" * 32)
        # 为 consistent_okp_private_jwk_still_round_trips 准备 jwk 场景数据
        jwk = jwt.algorithms.OKPAlgorithm.to_jwk(key, as_dict=True)
        # 为 consistent_okp_private_jwk_still_round_trips 准备 restored 场景数据
        restored = jwt.algorithms.OKPAlgorithm.from_jwk(jwk)
        # 经 jwt.encode 得到 token，保持认证材料在既有转换边界内流转
        token = jwt.encode({"sub": "dependency-regression"}, restored, algorithm="EdDSA")
        # 调用 self.assertEqual 完成 test_consistent_okp_private_jwk_still_round_trips 此阶段的边界操作
        self.assertEqual(jwt.decode(token, key.public_key(), algorithms=["EdDSA"])["sub"], "dependency-regression")

    # 验证 inconsistent_okp_private_jwk_is_rejected 场景，使用独立测试输入和断言
    def test_inconsistent_okp_private_jwk_is_rejected(self) -> None:
        # GHSA-x33g-cr3x-6449: declared public x must match the supplied private d.
        key = Ed25519PrivateKey.from_private_bytes(b"\x01" * 32)
        # 为 inconsistent_okp_private_jwk_is_rejected 准备 other_key 场景数据
        other_key = Ed25519PrivateKey.from_private_bytes(b"\x02" * 32)
        # 为 inconsistent_okp_private_jwk_is_rejected 准备 jwk 场景数据
        jwk = jwt.algorithms.OKPAlgorithm.to_jwk(key, as_dict=True)
        # 为 inconsistent_okp_private_jwk_is_rejected 准备 jwk['x'] 场景数据
        jwk["x"] = jwt.algorithms.OKPAlgorithm.to_jwk(other_key.public_key(), as_dict=True)["x"]
        # 把资源使用限定在 self.assertRaises(jwt.InvalidKeyError) 内，退出时交还上下文管理器收尾
        with self.assertRaises(jwt.InvalidKeyError):
            # 调用 jwt.algorithms.OKPAlgorithm.from_jwk 完成 test_inconsistent_okp_private_jwk_is_rejected 此阶段的边界操作
            jwt.algorithms.OKPAlgorithm.from_jwk(jwk)
