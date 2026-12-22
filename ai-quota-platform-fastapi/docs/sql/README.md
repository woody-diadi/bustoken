# 数据库初始化

**简体中文** | [English](README.en.md)

首次公开版本以 **1.12.10** 的当前结构为基线。本目录只分发两份初始化 SQL：

| 文件 | 用途 |
| --- | --- |
| [full/initial_schema.sql](full/initial_schema.sql) | 创建当前完整结构 |
| [seed/seed_data_full.sql](seed/seed_data_full.sql) | 写入正式基础配置，不创建真实用户或凭据 |

仅在空应用库按上述顺序执行，再按[部署指南](../operations/linux-deploy.md)运行正式管理员引导。应用启动不执行 DDL。已有安装不得重放 full/seed。

公开前的升级脚本、旧数据库快照和历史迁移测试留在维护者私有归档，不属于公开安装链路。后续公开版本出现真实结构变化时，才在应用目录 `migrations/` 新增迁移并登记到 `release-migrations.json`。当前登记表为空，最低已核验升级基线为 1.12.10；同结构升级保留数据和配置，不执行 SQL。
