"""
应用核心模块包初始化文件。

core 包包含了应用的核心基础设施组件，包括配置管理（config）、数据库会话管理
（database）、依赖注入（deps）、统一响应格式（response）、异常处理
（exceptions）以及核心业务服务（services 子包）。这些模块共同构成了
应用的底层骨架，为上层 API 路由和业务逻辑提供基础支持。

各子模块职责：
    - config: 应用配置，从环境变量加载
    - database: 异步数据库引擎与会话管理，含企业隔离
    - deps: FastAPI 依赖注入，认证与权限校验
    - response: 统一 JSON 响应格式封装
    - exceptions: 业务异常与全局异常处理器
    - services: 核心业务服务实现
"""
