"""Opt-in real HTTP checks against a separately provisioned loopback test lab.

Requires BUSTOKEN_SECURITY_LAB_DIR and matching process database selectors. Never
creates/drops schemas, resets data, contacts a supplier, or prints credentials.
"""

# 统一本模块的类型声明求值时机，支持前向引用而不提前加载依赖
from __future__ import annotations

# 装配 asyncio 依赖，使 test_security_http_lab 使用标准接口完成其职责
import asyncio

# 装配 base64 依赖，使 test_security_http_lab 使用标准接口完成其职责
import base64

# 装配 ThreadPoolExecutor 依赖，使 test_security_http_lab 使用标准接口完成其职责
from concurrent.futures import ThreadPoolExecutor

# 装配 ExitStack 依赖，使 test_security_http_lab 使用标准接口完成其职责
from contextlib import ExitStack

# 装配 json 依赖，使 test_security_http_lab 使用标准接口完成其职责
import json

# 装配 os 依赖，使 test_security_http_lab 使用标准接口完成其职责
import os

# 装配 Path 依赖，使 test_security_http_lab 使用标准接口完成其职责
from pathlib import Path

# 装配 random 依赖，使 test_security_http_lab 使用标准接口完成其职责
import random

# 装配 re 依赖，使 test_security_http_lab 使用标准接口完成其职责
import re

# 装配 secrets 依赖，使 test_security_http_lab 使用标准接口完成其职责
import secrets

# 装配 ssl 依赖，使 test_security_http_lab 使用标准接口完成其职责
import ssl

# 装配 uuid 依赖，使 test_security_http_lab 使用标准接口完成其职责
import uuid

# 依赖 httpx 的正式接口处理上游 HTTP 交互
import httpx

# 装配 pytest 依赖，使 test_security_http_lab 使用标准接口完成其职责
import pytest

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy import select

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.engine import URL

# 依赖 sqlalchemy 的正式接口处理数据库查询、事务和模型映射
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

# 复用真实实现 app.core.config，避免在本模块复制其规则
from app.core.config import settings

# 复用真实实现 app.domains.platform.models.enterprise，避免在本模块复制其规则
from app.domains.platform.models.enterprise import Enterprise

# 复用真实实现 app.domains.platform.models.ip_whitelist，避免在本模块复制其规则
from app.domains.platform.models.ip_whitelist import IpWhitelist

# 复用真实实现 app.domains.platform.models.user，避免在本模块复制其规则
from app.domains.platform.models.user import User


# 为 security_http_lab 准备 pytestmark 场景数据
pytestmark = pytest.mark.skipif(not os.environ.get('BUSTOKEN_SECURITY_LAB_DIR'), reason='explicit isolated HTTP lab required')


# 定义 Lab，集中描述该类型的数据与行为
class Lab:
    # 定义函数 __init__，接收 self, root
    def __init__(self, root: Path):
        # 为 __init__ 准备 self.root 场景数据
        self.root = root
        # 恢复 self.cfg 的结构化输入，后续逻辑只处理解析后的数据形状
        self.cfg = json.loads((root / 'private.json').read_text())
        # 核对 settings.MYSQL_HOST、self.cfg 满足 __init__ 的预期契约
        assert settings.MYSQL_HOST == self.cfg['MYSQL_HOST'] == '127.0.0.1'
        # 核对 settings.MYSQL_PORT、int、self.cfg 满足 __init__ 的预期契约
        assert settings.MYSQL_PORT == int(self.cfg['MYSQL_PORT']) == 13306
        # 核对 settings.MYSQL_DB、self.cfg 满足 __init__ 的预期契约
        assert self.cfg['MYSQL_DB'] == settings.MYSQL_DB
        # 核对 re.fullmatch、settings.MYSQL_DB 满足 __init__ 的预期契约
        assert re.fullmatch(r'tokenplatform_sql_review_[a-f0-9]{12}', settings.MYSQL_DB)
        # 为 __init__ 准备 self.context 场景数据
        self.context = ssl.create_default_context(cafile=root / 'test-ca.pem')
        # 为 __init__ 准备 self.stack 场景数据
        self.stack = ExitStack()
        # 为 __init__ 准备 self.clients 场景数据
        self.clients = {}
        # 为 __init__ 准备 self.tokens 场景数据
        self.tokens = {}
        # 为 __init__ 准备 self.ips 场景数据
        self.ips = iter(random.sample(range(30, 250), 20))
        # 为 __init__ 准备 self.evidence 场景数据
        self.evidence = Path(os.environ['BUSTOKEN_SECURITY_EVIDENCE'])
        # 调用 self.evidence.parent.mkdir 完成 __init__ 此阶段的边界操作
        self.evidence.parent.mkdir(parents=True, exist_ok=True)
        # 调用 asyncio.run 完成 __init__ 此阶段的边界操作
        asyncio.run(self.seed())

    # 定义函数 engine，接收 self
    def engine(self):
        # 将 create_async_engine、URL.create、settings.MYSQL_USER、se… 交还调用方，作为 engine 的处理结果
        return create_async_engine(URL.create('mysql+aiomysql', username=settings.MYSQL_USER,
            password=settings.MYSQL_PASSWORD, host='127.0.0.1', port=13306, database=settings.MYSQL_DB))

    # 定义异步函数 seed，接收 self
    async def seed(self):
        # 为 seed 准备 path 场景数据
        path = self.root / 'accounts.private.json'
        # 依据 path.exists 区分处理路径，保证 seed 只执行适用分支
        if path.exists():
            # 恢复 self.accounts 的结构化输入，后续逻辑只处理解析后的数据形状
            self.accounts = json.loads(path.read_text())
            # 在 seed 此路径结束处理，避免落入后续不适用的操作
            return
        # 为 seed 准备 engine 场景数据
        engine = self.engine()
        # 为 seed 准备 sessions 场景数据
        sessions = async_sessionmaker(engine, expire_on_commit=False)
        # 为 seed 准备 password 场景数据
        password = secrets.token_urlsafe(24) + 'aA1'
        # 为 seed 准备 self.accounts 场景数据
        self.accounts = {'password': password, 'users': {}}
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 sessions(), db.begin() 的生命周期内，由上下文完成退出处理
            async with sessions() as db, db.begin():
                # 逐轮处理 此处限定的输入，使 seed 按声明的范围推进
                for eid in (9001, 9002, 9003):
                    # 核对 db.get、Enterprise、eid 满足 seed 的预期契约
                    assert await db.get(Enterprise, eid) is None, 'preserve unexpected fixture records'
                    # 通过 db.add 维护 seed 的阶段集合，使后续成员处理基于最新状态
                    db.add(Enterprise(id=eid, name=f'Security tenant {eid}', code=f'security-{eid}'))
                # 将待写入变更同步至数据库，事务仍由调用方决定是否提交
                await db.flush()
                # 逐轮处理 此处限定的输入，使 seed 按声明的范围推进
                for uid, name, role, eid in (
                    (9201, 'owner_a', 'enterprise_owner', 9001),
                    (9202, 'employee_a', 'employee', 9001),
                    (9203, 'owner_b', 'enterprise_owner', 9002),
                    (9204, 'employee_b', 'employee', 9002),
                    (9206, 'ip_restricted', 'enterprise_owner', 9003),
                ):
                    # 为 seed 准备 row 场景数据
                    row = User(id=uid, username='security-' + name, role=role, enterprise_id=eid, is_active=True)
                    # 调用 row.set_password 完成 seed 此阶段的边界操作
                    row.set_password(password)
                    # 通过 db.add 维护 seed 的阶段集合，使后续成员处理基于最新状态
                    db.add(row)
                    # 为 seed 准备 self.accounts['users'][name] 场景数据
                    self.accounts['users'][name] = {'id': uid, 'username': row.username, 'enterprise_id': eid}
                # 通过 db.add 维护 seed 的阶段集合，使后续成员处理基于最新状态
                db.add(IpWhitelist(name='Security test: documentation address only', whitelist_type='admin_login',
                    enterprise_id=9003, allowed_ips=['192.0.2.44'], is_active=True))
            # 把资源使用限定在 path.open('x') 内，退出时交还上下文管理器收尾
            with path.open('x') as stream:
                # 调用 path.chmod 完成 seed 此阶段的边界操作
                path.chmod(0o600)
                # 通过 json.dump 交付 seed 的输出，使调用方或后续步骤取得结果
                json.dump(self.accounts, stream)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 seed 结束后继续占用该资源
            await engine.dispose()

    # 定义函数 ip，接收 self
    def ip(self):
        # 将 str、next、self.ips 交还调用方，作为 ip 的处理结果
        return '127.0.0.' + str(next(self.ips))

    # 定义函数 client，接收 self, ip, port
    def client(self, ip='127.0.0.1', port=18000):
        # 为 client 准备 key 场景数据
        key = ip, port
        # 依据 key、self.clients 区分处理路径，保证 client 只执行适用分支
        if key not in self.clients:
            # 为 client 准备 transport 场景数据
            transport = httpx.HTTPTransport(local_address=ip, verify=self.context, trust_env=False)
            # 为 client 准备 self.clients[key] 场景数据
            self.clients[key] = self.stack.enter_context(httpx.Client(transport=transport,
                base_url=f'https://127.0.0.1:{port}', trust_env=False, timeout=15,
                headers={'X-Operation-Comment': 'Authorized isolated security regression'}))
        # 将 self.clients、key 交还调用方，作为 client 的处理结果
        return self.clients[key]

    # 定义函数 request，接收 self, case, method, path, ip, port
    def request(self, case, method, path, *, ip='127.0.0.1', port=18000, **kwargs):
        # 保留 response 的实际执行结果，供 request 核对行为
        response = self.client(ip, port).request(method, path, **kwargs)
        # 为 request 准备 record 场景数据
        record = {'case': case, 'method': method, 'path': path, 'source': ip, 'port': port,
                  'status': response.status_code, 'trace_id': response.headers.get('x-trace-id')}
        # 把资源使用限定在 self.evidence.open('a') 内，退出时交还上下文管理器收尾
        with self.evidence.open('a') as stream:
            # 通过 stream.write 交付 request 的输出，使调用方或后续步骤取得结果
            stream.write(json.dumps(record) + '\n')
        # 将 response 交还调用方，作为 request 的处理结果
        return response

    # 定义函数 auth，接收 self, actor
    def auth(self, actor):
        # 依据 actor、self.tokens 区分处理路径，保证 auth 只执行适用分支
        if actor not in self.tokens:
            # 为 auth 准备 account 场景数据
            account = self.accounts['users'][actor]
            # 保留 response 的实际执行结果，供 auth 核对行为
            response = self.request('test-account-login', 'POST', '/api/v1/auth/login',
                json={'username': account['username'], 'password': self.accounts['password']})
            # 核对 response.status_code 满足 auth 的预期契约
            assert response.status_code == 200
            # 为 auth 准备 self.tokens[actor] 场景数据
            self.tokens[actor] = response.json()['data']['token']
        # 将 self.tokens、actor 交还调用方，作为 auth 的处理结果
        return {'Authorization': 'Bearer ' + self.tokens[actor]}


# 定义函数 lab，封装此处处理步骤
@pytest.fixture(scope='module')
def lab():
    # 为 lab 准备 instance 场景数据
    instance = Lab(Path(os.environ['BUSTOKEN_SECURITY_LAB_DIR']))
    # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
    try:
        # 向调用方逐项交付 instance
        yield instance
    # 无论前面成功或失败，均执行此处的最终收尾
    finally:
        # 完成 instance.stack.close 的资源收尾，避免 lab 结束后继续占用该资源
        instance.stack.close()


# 验证 login_ip_limit_cannot_be_reset_with_untrusted_header 场景，使用独立测试输入和断言
def test_login_ip_limit_cannot_be_reset_with_untrusted_header(lab):
    # 为 login_ip_limit_cannot_be_reset_with_untrusted_header 准备 ip 场景数据
    ip = lab.ip()
    # 为 login_ip_limit_cannot_be_reset_with_untrusted_header 准备 body 场景数据
    body = {'username': 'security-absent-' + uuid.uuid4().hex[:10], 'password': 'inert-incorrect-password'}
    # 按此处筛选与映射规则准备 statuses，限定后续处理的数据范围
    statuses = [lab.request('login-rate-limit', 'POST', '/api/v1/auth/login', ip=ip, json=body).status_code for _ in range(11)]
    # 核对 statuses 满足 login_ip_limit_cannot_be_reset_with_untrusted_header 的预期契约
    assert statuses == [401] * 10 + [429]
    # 保留 response 的实际执行结果，供 login_ip_limit_cannot_be_reset_with_untrusted_header 核对行为
    response = lab.request('login-rate-limit-forged-real-ip', 'POST', '/api/v1/auth/login', ip=ip,
        headers={'X-Real-IP': '192.0.2.' + str(random.randrange(100, 200))}, json=body)
    # 核对 response.status_code 满足 login_ip_limit_cannot_be_reset_with_untrusted_header 的预期契约
    assert response.status_code == 429, 'untrusted X-Real-IP must not obtain a fresh limiter bucket'


# 验证 management_whitelist_cannot_be_bypassed_with_untrusted_header 场景，使用独立测试输入和断言
def test_management_whitelist_cannot_be_bypassed_with_untrusted_header(lab):
    # 为 management_whitelist_cannot_be_bypassed_with_untrusted_header 准备 ip 场景数据
    ip = lab.ip()
    # 为 management_whitelist_cannot_be_bypassed_with_untrusted_header 准备 body 场景数据
    body = {'username': lab.accounts['users']['ip_restricted']['username'], 'password': lab.accounts['password']}
    # 为 management_whitelist_cannot_be_bypassed_with_untrusted_header 准备 denied 场景数据
    denied = lab.request('management-ip-denied', 'POST', '/api/v1/auth/login', ip=ip, json=body)
    # 核对 denied.status_code 满足 management_whitelist_cannot_be_bypassed_with_untrusted_header 的预期契约
    assert denied.status_code == 403
    # 为 management_whitelist_cannot_be_bypassed_with_untrusted_header 准备 forged 场景数据
    forged = lab.request('management-ip-forged-real-ip', 'POST', '/api/v1/auth/login', ip=ip,
        headers={'X-Real-IP': '192.0.2.44'}, json=body)
    # 核对 forged.status_code 满足 management_whitelist_cannot_be_bypassed_with_untrusted_header 的预期契约
    assert forged.status_code == 403, 'an untrusted source must not obtain a session by forging its IP'


# 验证 concurrent_password_failures_lock_only_test_account 场景，使用独立测试输入和断言
def test_concurrent_password_failures_lock_only_test_account(lab):
    # 为 concurrent_password_failures_lock_only_test_account 准备 username 场景数据
    username = 'security-lock-' + uuid.uuid4().hex[:10]
    # 定义异步函数 create，封装此处处理步骤
    async def create():
        # 为 create 准备 engine 场景数据
        engine = lab.engine()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 async_sessionmaker(engine)(), db.begin() 的生命周期内，由上下文完成退出处理
            async with async_sessionmaker(engine)() as db, db.begin():
                # 为 create 准备 row 场景数据
                row = User(username=username, role='employee', enterprise_id=9001, is_active=True)
                # 调用 row.set_password 完成 create 此阶段的边界操作
                row.set_password(lab.accounts['password'])
                # 通过 db.add 维护 create 的阶段集合，使后续成员处理基于最新状态
                db.add(row)
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 create 结束后继续占用该资源
            await engine.dispose()
    # 调用 asyncio.run 完成 test_concurrent_password_failures_lock_only_test_account 此阶段的边界操作
    asyncio.run(create())
    # 为 concurrent_password_failures_lock_only_test_account 准备 ip 场景数据
    ip = lab.ip()
    # 定义函数 fail，接收 _
    def fail(_):
        # 把资源使用限定在 httpx.Client(transport=httpx.HTTPTransport(local_… 内，退出时交还上下文管理器收尾
        with httpx.Client(transport=httpx.HTTPTransport(local_address=ip, verify=lab.context, trust_env=False),
                          base_url='https://127.0.0.1:18000', trust_env=False, timeout=20) as client:
            # 将 client.post(…).status_code、client.post、username 交还调用方，作为 fail 的处理结果
            return client.post('/api/v1/auth/login', json={'username': username, 'password': 'inert-wrong-password'}).status_code
    # 把资源使用限定在 ThreadPoolExecutor(max_workers=5) 内，退出时交还上下文管理器收尾
    with ThreadPoolExecutor(max_workers=5) as executor:
        # 核对 list、executor.map、fail、range 满足 concurrent_password_failures_lock_only_test_account 的预期契约
        assert list(executor.map(fail, range(5))) == [401] * 5
    # 保留 response 的实际执行结果，供 concurrent_password_failures_lock_only_test_account 核对行为
    response = lab.request('account-lock-after-five-concurrent-failures', 'POST', '/api/v1/auth/login', ip=ip,
        json={'username': username, 'password': lab.accounts['password']})
    # 核对 response.status_code 满足 concurrent_password_failures_lock_only_test_account 的预期契约
    assert response.status_code == 401
    # 定义异步函数 verify，封装此处处理步骤
    async def verify():
        # 为 verify 准备 engine 场景数据
        engine = lab.engine()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 async_sessionmaker(engine)() 的生命周期内，由上下文完成退出处理
            async with async_sessionmaker(engine)() as db:
                # 为 verify 准备 row 场景数据
                row = await db.scalar(select(User).where(User.username == username))
                # 核对 row.failed_login_attempts 满足 verify 的预期契约
                assert row.failed_login_attempts == 5
                # 核对 row.locked_until 满足 verify 的预期契约
                assert row.locked_until is not None
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 verify 结束后继续占用该资源
            await engine.dispose()
    # 调用 asyncio.run 完成 test_concurrent_password_failures_lock_only_test_account 此阶段的边界操作
    asyncio.run(verify())


# 验证 anonymous_management_access_is_rejected 场景，使用独立测试输入和断言
@pytest.mark.parametrize('path', ['/api/v1/auth/profile', '/api/v1/users', '/api/v1/enterprises'])
def test_anonymous_management_access_is_rejected(lab, path):
    # 核对 lab.request(…).status_code、lab.request、path 满足 anonymous_management_access_is_rejected 的预期契约
    assert lab.request('anonymous-permission', 'GET', path).status_code == 401


# 验证 employee_cannot_promote_self_or_unlock_accounts 场景，使用独立测试输入和断言
def test_employee_cannot_promote_self_or_unlock_accounts(lab):
    # 为 employee_cannot_promote_self_or_unlock_accounts 准备 headers 场景数据
    headers = lab.auth('employee_a')
    # 保留 response 的实际执行结果，供 employee_cannot_promote_self_or_unlock_accounts 核对行为
    response = lab.request('employee-self-promotion', 'PUT', '/api/v1/users/9202', headers=headers, json={'role': 'admin'})
    # 核对 response.status_code 满足 employee_cannot_promote_self_or_unlock_accounts 的预期契约
    assert response.status_code == 403
    # 保留 response 的实际执行结果，供 employee_cannot_promote_self_or_unlock_accounts 核对行为
    response = lab.request('employee-reset-lock', 'POST', '/api/v1/auth/reset-lock', headers=headers, json={'user_id': 9204})
    # 核对 response.status_code 满足 employee_cannot_promote_self_or_unlock_accounts 的预期契约
    assert response.status_code == 403


# 验证 owner_cannot_read_or_write_another_tenant_user 场景，使用独立测试输入和断言
def test_owner_cannot_read_or_write_another_tenant_user(lab):
    # 为 owner_cannot_read_or_write_another_tenant_user 准备 headers 场景数据
    headers = lab.auth('owner_a')
    # 核对 lab.request(…).status_code、lab.request、headers 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert lab.request('same-tenant-positive-control', 'GET', '/api/v1/users/9202', headers=headers).status_code == 200
    # 保留 response 的实际执行结果，供 owner_cannot_read_or_write_another_tenant_user 核对行为
    response = lab.request('cross-tenant-user-read', 'GET', '/api/v1/users/9204', headers=headers)
    # 核对 response.status_code 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert response.status_code in {403, 404}, 'cross-tenant reads must be denied or conceal the resource'
    # 保留 response 的实际执行结果，供 owner_cannot_read_or_write_another_tenant_user 核对行为
    response = lab.request('cross-tenant-user-write', 'PUT', '/api/v1/users/9204', headers=headers,
        json={'position': 'must-not-be-written'})
    # 核对 response.status_code 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert response.status_code in {403, 404}, 'cross-tenant writes must be denied or conceal the resource'
    # 核对 lab.request(…).status_code、lab.request、headers 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert lab.request('cross-tenant-business-time', 'GET', '/api/v1/business-time', headers=headers,
        params={'enterprise_id': 9002}).status_code == 403
    # 保留 response 的实际执行结果，供 owner_cannot_read_or_write_another_tenant_user 核对行为
    response = lab.request('cross-tenant-list-filter', 'GET', '/api/v1/users', headers=headers, params={'enterprise_id': 9002})
    # 核对 response.status_code 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert response.status_code == 200
    # 核对 response.text 满足 owner_cannot_read_or_write_another_tenant_user 的预期契约
    assert 'security-employee_b' not in response.text
    # 定义异步函数 unchanged，封装此处处理步骤
    async def unchanged():
        # 为 unchanged 准备 engine 场景数据
        engine = lab.engine()
        # 执行受保护的操作，并按下方异常分支处理失败或完成收尾
        try:
            # 将数据库操作限定在 async_sessionmaker(engine)() 的生命周期内，由上下文完成退出处理
            async with async_sessionmaker(engine)() as db:
                # 核对 Await.position、db.get、User 满足 unchanged 的预期契约
                assert (await db.get(User, 9204)).position != 'must-not-be-written'
                # 核对 Await.role、db.get、User 满足 unchanged 的预期契约
                assert (await db.get(User, 9202)).role == 'employee'
        # 无论前面成功或失败，均执行此处的最终收尾
        finally:
            # 完成 engine.dispose 的资源收尾，避免 unchanged 结束后继续占用该资源
            await engine.dispose()
    # 调用 asyncio.run 完成 test_owner_cannot_read_or_write_another_tenant_user 此阶段的边界操作
    asyncio.run(unchanged())


# 验证 sql_injection_does_not_authenticate 场景，使用独立测试输入和断言
@pytest.mark.parametrize('payload', ["' OR 1=1 --", '" OR "1"="1', "admin' UNION SELECT NULL --"])
def test_sql_injection_does_not_authenticate(lab, payload):
    # 保留 response 的实际执行结果，供 sql_injection_does_not_authenticate 核对行为
    response = lab.request('login-sql-injection', 'POST', '/api/v1/auth/login', ip=lab.ip(),
        json={'username': payload, 'password': 'inert-wrong-password'})
    # 核对 response.status_code 满足 sql_injection_does_not_authenticate 的预期契约
    assert response.status_code == 401
    # 核对 response.text.lower 满足 sql_injection_does_not_authenticate 的预期契约
    assert 'sqlalchemy' not in response.text.lower() and 'mysql' not in response.text.lower()


# 验证 sql_injection_filters_are_bound_and_typed 场景，使用独立测试输入和断言
def test_sql_injection_filters_are_bound_and_typed(lab):
    # 为 sql_injection_filters_are_bound_and_typed 准备 headers 场景数据
    headers = lab.auth('owner_a')
    # 保留 response 的实际执行结果，供 sql_injection_filters_are_bound_and_typed 核对行为
    response = lab.request('search-sql-injection', 'GET', '/api/v1/users', headers=headers, params={'search': "' OR 1=1 --"})
    # 核对 response.status_code 满足 sql_injection_filters_are_bound_and_typed 的预期契约
    assert response.status_code == 200
    # 核对 response.text 满足 sql_injection_filters_are_bound_and_typed 的预期契约
    assert 'security-employee_b' not in response.text
    # 核对 lab.request(…).status_code、lab.request、headers 满足 sql_injection_filters_are_bound_and_typed 的预期契约
    assert lab.request('integer-query-injection', 'GET', '/api/v1/users', headers=headers,
        params={'enterprise_id': '9001 OR 1=1'}).status_code == 422


# 验证 tampered_and_unsigned_tokens_are_rejected 场景，使用独立测试输入和断言
def test_tampered_and_unsigned_tokens_are_rejected(lab):
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 original 场景数据
    original = lab.auth('employee_a')['Authorization'].removeprefix('Bearer ')
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 (header, payload, signature) 场景数据
    header, payload, signature = original.split('.')
    # 恢复 claims 的结构化输入，后续逻辑只处理解析后的数据形状
    claims = json.loads(base64.urlsafe_b64decode(payload + '=' * (-len(payload) % 4)))
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 claims['role'] 场景数据
    claims['role'] = 'admin'
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 claims['user_id'] 场景数据
    claims['user_id'] = 1
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 altered 场景数据
    altered = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
    # 为 tampered_and_unsigned_tokens_are_rejected 准备 none_header 场景数据
    none_header = base64.urlsafe_b64encode(b'{"alg":"none","typ":"JWT"}').decode().rstrip('=')
    # 逐轮处理 signature、altered、none_header、header，使 test_tampered_and_unsigned_tokens_are_rejected 按声明的范围推进
    for token in (header + '.' + altered + '.' + signature, none_header + '.' + altered + '.'):
        # 保留 response 的实际执行结果，供 tampered_and_unsigned_tokens_are_rejected 核对行为
        response = lab.request('jwt-signature-bypass', 'GET', '/api/v1/auth/profile', headers={'Authorization': 'Bearer ' + token})
        # 核对 response.status_code 满足 tampered_and_unsigned_tokens_are_rejected 的预期契约
        assert response.status_code == 401


# 验证 private_files_and_debug_routes_are_not_served 场景，使用独立测试输入和断言
@pytest.mark.parametrize('path', ['/.env', '/.git/config', '/docs', '/openapi.json'])
def test_private_files_and_debug_routes_are_not_served(lab, path):
    # 保留 response 的实际执行结果，供 private_files_and_debug_routes_are_not_served 核对行为
    response = lab.request('private-file-or-debug-route', 'GET', path)
    # 核对 response.status_code 满足 private_files_and_debug_routes_are_not_served 的预期契约
    assert response.status_code == 404
    # 核对 response.text、lab.cfg 满足 private_files_and_debug_routes_are_not_served 的预期契约
    assert lab.cfg['SECRET_KEY'] not in response.text


# 验证 profile_does_not_return_password_hash_or_totp_secret 场景，使用独立测试输入和断言
def test_profile_does_not_return_password_hash_or_totp_secret(lab):
    # 保留 response 的实际执行结果，供 profile_does_not_return_password_hash_or_totp_secret 核对行为
    response = lab.request('profile-sensitive-fields', 'GET', '/api/v1/auth/profile', headers=lab.auth('employee_a'))
    # 核对 response.status_code 满足 profile_does_not_return_password_hash_or_totp_secret 的预期契约
    assert response.status_code == 200
    # 为 profile_does_not_return_password_hash_or_totp_secret 准备 data 场景数据
    data = response.json()['data']
    # 核对 data.keys 满足 profile_does_not_return_password_hash_or_totp_secret 的预期契约
    assert not {'password', 'password_hash', 'totp_secret', 'totp_pending_secret', 'refresh_token'} & data.keys()


# 验证 validation_response_does_not_echo_submitted_password 场景，使用独立测试输入和断言
def test_validation_response_does_not_echo_submitted_password(lab):
    # 为 validation_response_does_not_echo_submitted_password 准备 sentinel 场景数据
    sentinel = 'SECURITY_PASSWORD_SENTINEL_' + 'x' * 140
    # 保留 response 的实际执行结果，供 validation_response_does_not_echo_submitted_password 核对行为
    response = lab.request('password-validation-redaction', 'POST', '/api/v1/auth/login', ip=lab.ip(),
        json={'username': 'security-validation', 'password': sentinel})
    # 核对 response.status_code 满足 validation_response_does_not_echo_submitted_password 的预期契约
    assert response.status_code == 422
    # 核对 sentinel、response.text 满足 validation_response_does_not_echo_submitted_password 的预期契约
    assert sentinel not in response.text, 'password values should not be copied into validation responses'


# 验证 refresh_rotation_rejects_replay_and_wrong_token_type 场景，使用独立测试输入和断言
def test_refresh_rotation_rejects_replay_and_wrong_token_type(lab):
    # 为 refresh_rotation_rejects_replay_and_wrong_token_type 准备 ip 场景数据
    ip = lab.ip()
    # 保留 response 的实际执行结果，供 refresh_rotation_rejects_replay_and_wrong_token_type 核对行为
    response = lab.request('refresh-login-positive-control', 'POST', '/api/v1/auth/login', ip=ip,
        json={'username': lab.accounts['users']['employee_b']['username'], 'password': lab.accounts['password']})
    # 核对 response.status_code 满足 refresh_rotation_rejects_replay_and_wrong_token_type 的预期契约
    assert response.status_code == 200
    # 为 refresh_rotation_rejects_replay_and_wrong_token_type 准备 old_refresh 场景数据
    old_refresh = response.json()['data']['refresh_token']
    # 为 refresh_rotation_rejects_replay_and_wrong_token_type 准备 rotated 场景数据
    rotated = lab.request('refresh-rotation', 'POST', '/api/v1/auth/refresh', ip=ip, json={'refresh_token': old_refresh})
    # 核对 rotated.status_code 满足 refresh_rotation_rejects_replay_and_wrong_token_type 的预期契约
    assert rotated.status_code == 200
    # 保留 response 的实际执行结果，供 refresh_rotation_rejects_replay_and_wrong_token_type 核对行为
    response = lab.request('refresh-replay', 'POST', '/api/v1/auth/refresh', ip=ip, json={'refresh_token': old_refresh})
    # 核对 response.status_code 满足 refresh_rotation_rejects_replay_and_wrong_token_type 的预期契约
    assert response.status_code == 401
    # 保留 response 的实际执行结果，供 refresh_rotation_rejects_replay_and_wrong_token_type 核对行为
    response = lab.request('refresh-as-access-token', 'GET', '/api/v1/auth/profile', ip=ip,
        headers={'Authorization': 'Bearer ' + rotated.json()['data']['refresh_token']})
    # 核对 response.status_code 满足 refresh_rotation_rejects_replay_and_wrong_token_type 的预期契约
    assert response.status_code == 401
    # 保留 response 的实际执行结果，供 refresh_rotation_rejects_replay_and_wrong_token_type 核对行为
    response = lab.request('rotated-access-positive-control', 'GET', '/api/v1/auth/profile', ip=ip,
        headers={'Authorization': 'Bearer ' + rotated.json()['data']['token']})
    # 核对 response.status_code 满足 refresh_rotation_rejects_replay_and_wrong_token_type 的预期契约
    assert response.status_code == 200


# 验证 cors_preflight_does_not_authorize_arbitrary_origins 场景，使用独立测试输入和断言
def test_cors_preflight_does_not_authorize_arbitrary_origins(lab):
    # 保留 response 的实际执行结果，供 cors_preflight_does_not_authorize_arbitrary_origins 核对行为
    response = lab.request('cors-untrusted-origin', 'OPTIONS', '/api/v1/auth/profile', headers={
        'Origin': 'https://attacker.invalid', 'Access-Control-Request-Method': 'GET'})
    # 核对 response.status_code 满足 cors_preflight_does_not_authorize_arbitrary_origins 的预期契约
    assert response.status_code == 400
    # 核对 response.headers 满足 cors_preflight_does_not_authorize_arbitrary_origins 的预期契约
    assert 'access-control-allow-origin' not in response.headers
    # 保留 response 的实际执行结果，供 cors_preflight_does_not_authorize_arbitrary_origins 核对行为
    response = lab.request('cors-allowed-origin-positive-control', 'OPTIONS', '/api/v1/auth/profile', headers={
        'Origin': 'http://127.0.0.1:13000', 'Access-Control-Request-Method': 'GET'})
    # 核对 response.status_code 满足 cors_preflight_does_not_authorize_arbitrary_origins 的预期契约
    assert response.status_code == 200
    # 核对 response.headers 满足 cors_preflight_does_not_authorize_arbitrary_origins 的预期契约
    assert response.headers['access-control-allow-origin'] == 'http://127.0.0.1:13000'


# 验证 gateway_rejects_missing_keys_and_management_jwt 场景，使用独立测试输入和断言
@pytest.mark.parametrize(('path', 'body', 'extra_headers'), [
    ('/v1/chat/completions', {'model': 'security-mock', 'messages': []}, {}),
    ('/v1/responses', {'model': 'security-mock', 'input': 'hello'}, {}),
    ('/v1/messages', {'model': 'security-mock', 'messages': [], 'max_tokens': 8}, {'anthropic-version': '2023-06-01'}),
])
@pytest.mark.parametrize('credential', ['missing', 'jwt'])
def test_gateway_rejects_missing_keys_and_management_jwt(lab, path, body, extra_headers, credential):
    # 为 gateway_rejects_missing_keys_and_management_jwt 准备 headers 场景数据
    headers = dict(extra_headers)
    # 依据 credential 区分处理路径，保证 test_gateway_rejects_missing_keys_and_management_jwt 只执行适用分支
    if credential == 'jwt':
        # 为 gateway_rejects_missing_keys_and_management_jwt 准备 token 场景数据
        token = lab.auth('employee_a')['Authorization']
        # 为 gateway_rejects_missing_keys_and_management_jwt 准备 headers['Authorization'] 场景数据
        headers['Authorization'] = token
        # 为 gateway_rejects_missing_keys_and_management_jwt 准备 headers['x-api-key'] 场景数据
        headers['x-api-key'] = token.removeprefix('Bearer ')
    # 保留 response 的实际执行结果，供 gateway_rejects_missing_keys_and_management_jwt 核对行为
    response = lab.request('gateway-credential-boundary-' + credential, 'POST', path,
        port=18001, headers=headers, json=body)
    # 核对 response.status_code 满足 gateway_rejects_missing_keys_and_management_jwt 的预期契约
    assert response.status_code == 401


# 验证 service_roles_do_not_expose_each_others_routes 场景，使用独立测试输入和断言
@pytest.mark.parametrize(('port', 'path', 'method'), [(18001, '/api/v1/auth/login', 'POST'), (18002, '/api/v1/users', 'GET'), (18000, '/v1/chat/completions', 'POST')])
def test_service_roles_do_not_expose_each_others_routes(lab, port, path, method):
    # 核对 lab.request(…).status_code、lab.request、method、path、port 满足 service_roles_do_not_expose_each_others_routes 的预期契约
    assert lab.request('service-role-isolation', method, path, port=port).status_code == 404
