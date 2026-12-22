"""
SSRF 防护 URL 验证器测试模块。

测试 webhook URL 验证功能，确保阻止：
- 危险协议（file://, gopher://, dict://）
- 私有 IP 地址（10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16）
- 回环地址（127.0.0.0/8, ::1）
- 链路本地地址（169.254.0.0/16, fe80::/10）
- 云元数据地址（169.254.169.254）
"""

# 模块说明：实现 test_url_validator 的职责、边界和可观察行为。

# 复用真实实现 app.utils.url_validator，避免在本模块复制其规则
from app.utils.url_validator import validate_webhook_url


# 业务意图：webhook URL SSRF 防护测试
class TestValidateWebhookUrl:
    """webhook URL SSRF 防护测试"""

    # ==================== 合法 URL（应该通过）====================

    def test_valid_dingtalk_webhook(self):
        """钉钉官方 webhook 应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://oapi.dingtalk.com/robot/send?access_token=xxx"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：飞书官方 webhook 应该通过
    def test_valid_feishu_webhook(self):
        """飞书官方 webhook 应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://open.feishu.cn/open-apis/bot/v2/hook/xxx"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：企业微信官方 webhook 应该通过
    def test_valid_wecom_webhook(self):
        """企业微信官方 webhook 应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://qyapi.weixin.qq.com/cgi-bin/webhook/send?key=xxx"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：合法的自定义 webhook 应该通过
    def test_valid_custom_webhook(self):
        """合法的自定义 webhook 应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://hooks.example.test/services/demo"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：HTTP 协议的合法域名应该通过
    def test_valid_http_webhook(self):
        """HTTP 协议的合法域名应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://example.com/webhook"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：带端口的合法域名应该通过
    def test_valid_webhook_with_port(self):
        """带端口的合法域名应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://example.com:8080/webhook"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # 业务意图：带路径的合法 URL 应该通过
    def test_valid_webhook_with_path(self):
        """带路径的合法 URL 应该通过"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "https://example.com/api/v1/webhook/notify"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is True

    # ==================== 危险协议（应该阻止）====================

    def test_block_file_protocol(self):
        """file:// 协议应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "file:///etc/passwd"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：gopher:// 协议应该被阻止
    def test_block_gopher_protocol(self):
        """gopher:// 协议应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "gopher://127.0.0.1:6379/_SET%20hack%201"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：dict:// 协议应该被阻止
    def test_block_dict_protocol(self):
        """dict:// 协议应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "dict://127.0.0.1:6379/INFO"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：ftp:// 协议应该被阻止
    def test_block_ftp_protocol(self):
        """ftp:// 协议应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "ftp://10.0.0.1/files"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 回环地址（应该阻止）====================

    def test_block_127_0_0_1(self):
        """127.0.0.1 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://127.0.0.1:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：127.x.x.x 应该被阻止
    def test_block_127_x_x_x(self):
        """127.x.x.x 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://127.0.0.2:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：localhost 应该被阻止
    def test_block_localhost(self):
        """localhost 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://localhost:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 私有 IP - 10.0.0.0/8（应该阻止）====================

    def test_block_10_0_0_1(self):
        """10.0.0.1 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://10.0.0.1:6379/INFO"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：10.255.255.255 应该被阻止
    def test_block_10_255_255_255(self):
        """10.255.255.255 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://10.255.255.255/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：10.1.2.3 应该被阻止
    def test_block_10_1_2_3(self):
        """10.1.2.3 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://10.1.2.3:8080/webhook"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 私有 IP - 172.16.0.0/12（应该阻止）====================

    def test_block_172_16_0_1(self):
        """172.16.0.1 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://172.16.0.1:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：172.31.255.255 应该被阻止
    def test_block_172_31_255_255(self):
        """172.31.255.255 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://172.31.255.255/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 私有 IP - 192.168.0.0/16（应该阻止）====================

    def test_block_192_168_0_1(self):
        """192.168.0.1 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://192.168.0.1:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：192.168.1.100 应该被阻止
    def test_block_192_168_1_100(self):
        """192.168.1.100 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://192.168.1.100/webhook"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 链路本地地址（应该阻止）====================

    def test_block_169_254_0_1(self):
        """169.254.0.1 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://169.254.0.1/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：169.254.169.254（AWS 元数据）应该被阻止
    def test_block_169_254_169_254(self):
        """169.254.169.254（AWS 元数据）应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://169.254.169.254/latest/meta-data/"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：GCP 元数据地址应该被阻止
    def test_block_169_254_169_254_gcp(self):
        """GCP 元数据地址应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://169.254.169.254/computeMetadata/v1/"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # ==================== 边界情况 ====================

    def test_block_empty_url(self):
        """空 URL 应该被阻止"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url("") is False

    # 业务意图：None URL 应该被阻止
    def test_block_none_url(self):
        """None URL 应该被阻止"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(None) is False

    # 业务意图：没有协议的 URL 应该被阻止
    def test_block_no_scheme(self):
        """没有协议的 URL 应该被阻止"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url("example.com/webhook") is False

    # 业务意图：无效 URL 应该被阻止
    def test_block_invalid_url(self):
        """无效 URL 应该被阻止"""
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url("not-a-url") is False

    # 业务意图：带凭据的私有 IP 应该被阻止
    def test_block_ip_with_credentials(self):
        """带凭据的私有 IP 应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://user:pass@10.0.0.1/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False

    # 业务意图：IPv6 回环地址应该被阻止
    def test_block_ipv6_loopback(self):
        """IPv6 回环地址应该被阻止"""
        # 准备 url，作为当前流程的中间状态或输出数据。
        url = "http://[::1]:8080/api"
        # 保证内部不变量成立，避免无效状态继续传播。
        assert validate_webhook_url(url) is False
