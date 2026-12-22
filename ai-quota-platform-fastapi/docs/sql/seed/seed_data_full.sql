-- =====================================================================
-- Bustoken accounting production baseline seed
-- MySQL 8.0+ / utf8mb4 / UTC
--
-- This file contains public configuration only. It never creates users,
-- credentials, provider accounts, funded quota, usage, or demo facts. The
-- canonical enterprise root account and its zero projection are identities,
-- not a balance grant.
-- Re-running the file is deterministic and idempotent.
-- =====================================================================

USE `tokenplatform`;
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
SET NAMES utf8mb4;
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
SET time_zone = '+00:00';

START TRANSACTION;

-- Stable enterprise bootstrap. The first administrator is provisioned by the
-- application through an out-of-band secret, never by SQL seed data.
INSERT INTO `enterprises`
(
  `id`,`name`,`code`,`contact_name`,`contact_email`,`contact_phone`,
  `config`,`base_currency`,`financial_timezone`,`cost_rounding_scale`,
  `cost_rounding_mode`,`is_active`,`created_at`,`updated_at`
)
VALUES
(
  1,'默认企业','default',NULL,NULL,NULL,
  '{"architecture":"domains","api_version":"v1","timezone":"UTC","credential_provisioning":"required"}',
  'CNY','Asia/Shanghai',6,'ROUND_HALF_UP',
  1,'2026-08-06 00:00:00.000000','2026-08-06 00:00:00.000000'
)
ON DUPLICATE KEY UPDATE `id`=`enterprises`.`id`;

-- QUOTA-EQ represents CNY by default. Cross-currency versions are published
-- by an authenticated administrator from the valuation page and are not
-- fabricated by this user-free production seed.
INSERT INTO `quota_eq_valuation_policies`
(
  `id`,`quota_eq_currency`,`locked_at`,`locked_reason`,`updated_by_user_id`,
  `created_at`,`updated_at`,`version`
)
VALUES
(
  1,'CNY',NULL,NULL,NULL,
  '2026-09-02 00:00:00.000000','2026-09-02 00:00:00.000000',1
)
ON DUPLICATE KEY UPDATE `id`=`id`;

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
INSERT INTO `operation_reason_codes`
(
  `id`,`enterprise_id`,`scene`,`code`,`name_zh_cn`,`name_en`,
  `description`,`note_policy`,`status`,`is_default`,`sort_order`,
  `created_by_user_id`,`updated_by_user_id`,`created_at`,`updated_at`,`version`
)
VALUES
(10001,1,'quota_allocation','budget_distribution','预算分配',NULL,NULL,'optional','active',1,20,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10002,1,'quota_allocation','organization_rebalance','组织额度调配',NULL,NULL,'optional','active',0,30,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10003,1,'quota_allocation','temporary_support','临时额度支持',NULL,NULL,'required','active',0,40,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10004,1,'quota_reclaim','unused_quota_recovery','未使用额度回收',NULL,NULL,'optional','active',1,50,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10005,1,'quota_reclaim','organization_rebalance','组织额度调配',NULL,NULL,'optional','active',0,60,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10006,1,'quota_reclaim','scope_closed','组织范围关闭',NULL,NULL,'required','active',0,70,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10007,1,'quota_adjustment_credit','manual_correction','人工账务修正',NULL,NULL,'required','active',1,80,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10008,1,'quota_adjustment_credit','approved_top_up','审批追加额度',NULL,NULL,'optional','active',0,90,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10009,1,'quota_adjustment_credit','service_compensation','服务补偿',NULL,NULL,'required','active',0,100,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10010,1,'quota_adjustment_debit','manual_correction','人工账务修正',NULL,NULL,'required','active',1,110,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10011,1,'quota_adjustment_debit','risk_control_deduction','风控扣减',NULL,NULL,'required','active',0,120,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10012,1,'quota_adjustment_debit','duplicate_credit_reversal','重复入账冲回',NULL,NULL,'required','active',0,130,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10013,1,'project_quota_allocation','project_initial_funding','项目初始拨款',NULL,NULL,'optional','active',1,140,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10014,1,'project_quota_allocation','project_supplemental_funding','项目追加拨款',NULL,NULL,'required','active',0,150,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10015,1,'project_quota_allocation','project_budget_rebalance','项目预算调配',NULL,NULL,'optional','active',0,160,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10016,1,'project_quota_adjustment_credit','project_budget_increase','项目预算调增',NULL,NULL,'optional','active',1,170,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10017,1,'project_quota_adjustment_credit','project_correction','项目额度修正',NULL,NULL,'required','active',0,180,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10018,1,'project_quota_adjustment_debit','project_budget_reduction','项目预算调减',NULL,NULL,'optional','active',1,190,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10019,1,'project_quota_adjustment_debit','project_correction','项目额度修正',NULL,NULL,'required','active',0,200,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10020,1,'project_department_allocation','department_initial_funding','部门初始拨款',NULL,NULL,'optional','active',1,210,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10021,1,'project_department_allocation','department_supplemental_funding','部门追加拨款',NULL,NULL,'required','active',0,220,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10022,1,'project_department_allocation','department_rebalance','项目部门间调配',NULL,NULL,'optional','active',0,230,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10023,1,'project_close','project_completed','项目已完成',NULL,NULL,'optional','active',1,240,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10024,1,'project_close','project_cancelled','项目取消',NULL,NULL,'required','active',0,250,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10025,1,'project_close','project_merged','项目合并',NULL,NULL,'required','active',0,260,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10026,1,'project_close','project_replaced','项目被继任项目替代',NULL,NULL,'required','active',0,270,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10027,1,'project_close','other','其他',NULL,NULL,'required','active',0,280,NULL,NULL,'2026-08-24 00:00:00.000000','2026-08-24 00:00:00.000000',1),
(10028,1,'quota_grant','temporary_discount','临时折扣增发',NULL,NULL,'required','active',1,130,NULL,NULL,'2026-08-30 00:00:00.000000','2026-08-30 00:00:00.000000',1),
(10029,1,'quota_grant','service_compensation','服务补偿增发',NULL,NULL,'required','active',0,140,NULL,NULL,'2026-08-30 00:00:00.000000','2026-08-30 00:00:00.000000',1),
(10030,1,'quota_grant','manual_entitlement','人工权益增发',NULL,NULL,'required','active',0,150,NULL,NULL,'2026-08-30 00:00:00.000000','2026-08-30 00:00:00.000000',1)
ON DUPLICATE KEY UPDATE
  `name_zh_cn`=VALUES(`name_zh_cn`),
  `name_en`=VALUES(`name_en`),
  `description`=VALUES(`description`),
  `note_policy`=VALUES(`note_policy`),
  `status`=VALUES(`status`),
  `is_default`=VALUES(`is_default`),
  `sort_order`=VALUES(`sort_order`),
  `updated_at`=VALUES(`updated_at`),
  `version`=VALUES(`version`);

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
INSERT INTO `quota_accounts`
(
  `id`,`enterprise_id`,`code`,`name`,`scope_type`,`subject_key`,
  `parent_quota_account_id`,`department_id`,`project_id`,
  `project_department_allocation_id`,`user_id`,`access_key_id`,
  `warning_threshold_ratio`,`status`,`created_at`,`updated_at`,`version`
)
VALUES
(
  4001,1,'enterprise-1','Default enterprise QUOTA-EQ','enterprise','enterprise:1',
  NULL,NULL,NULL,NULL,NULL,NULL,0.800000,'active',
  '2026-08-06 00:00:00.000000','2026-08-06 00:00:00.000000',1
)
ON DUPLICATE KEY UPDATE `id`=`id`;

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
INSERT INTO `quota_balance_projections`
(
  `id`,`enterprise_id`,`quota_account_id`,`credited_quota_eq`,`debited_quota_eq`,
  `reserved_quota_eq`,`available_quota_eq`,`overdrawn`,`last_ledger_entry_id`,
  `last_reservation_event_id`,`rebuilt_at`,`created_at`,`updated_at`,`version`
)
VALUES
(
  7802,1,4001,0.000000000000,0.000000000000,0.000000000000,
  0.000000000000,0,NULL,NULL,NULL,
  '2026-08-06 00:00:00.000000','2026-08-06 00:00:00.000000',1
)
ON DUPLICATE KEY UPDATE `id`=`id`;

-- Built-in role identities. Their effective access is generated from registered
-- features and constrained by server-side role/data-scope checks.
INSERT INTO `roles`
(
  `id`,`name`,`code`,`description`,`permissions`,`is_system`,`is_active`,
  `enterprise_id`,`created_by`,`created_at`,`updated_at`,`deleted_at`
)
VALUES
(
  1,'系统管理员','system_admin','企业内完整管理权限',
  '[]',
  1,1,1,NULL,'2026-07-18 00:00:00.000000','2026-07-18 00:00:00.000000',NULL
),
(
  2,'企业主','enterprise_owner','企业资源治理与审计权限',
  '["menu.quota_governance","menu.supply_management","menu.cost_management","function.list_quota_accounts","function.allocate_quota_transaction","function.create_provider_account","function.create_cost_version"]',
  1,1,1,NULL,'2026-07-18 00:00:00.000000','2026-07-18 00:00:00.000000',NULL
),
(
  3,'部门管理员','department_admin','部门日常治理权限',
  '["menu.quota_governance","function.list_access_key_issuances","function.create_access_key_issuance","function.list_access_keys","function.list_usage"]',
  1,1,1,NULL,'2026-07-18 00:00:00.000000','2026-07-18 00:00:00.000000',NULL
),
(
  4,'项目经理','project_manager','项目与项目预算治理权限',
  '["menu.quota_governance","function.list_projects","function.project_quota_allocation","function.project_quota_adjustment","function.end_project","function.close_project_route"]',
  1,1,1,NULL,'2026-07-18 00:00:00.000000','2026-07-18 00:00:00.000000',NULL
),
(
  5,'普通员工','employee','个人资源查询权限',
  '["menu.my_keys","function.list_access_key_issuances","function.claim_access_key_issuance","function.list_access_keys","function.list_usage"]',
  1,1,1,NULL,'2026-07-18 00:00:00.000000','2026-07-18 00:00:00.000000',NULL
),
(
  6,'财务管理员','finance_admin','企业额度与实际成本管理权限',
  '["menu.quota_governance","menu.cost_management","function.allocate_quota_transaction","function.adjust_quota_transaction","function.create_cost_version","function.publish_cost_version","function.create_fx_version","function.publish_fx_version","function.costs_overview"]',
  1,1,1,NULL,'2026-08-08 00:00:00.000000','2026-08-08 00:00:00.000000',NULL
),
(
  7,'运营管理员','operations_admin','供应配置与成本草稿录入权限',
  '["menu.supply_management","menu.cost_management","function.list_providers","function.create_provider","function.update_provider","function.list_provider_accounts","function.create_provider_account","function.update_provider_account","function.list_account_pools","function.create_account_pool","function.add_pool_membership","function.create_cost_version","function.add_cost_rate_line"]',
  1,1,1,NULL,'2026-08-08 00:00:00.000000','2026-08-08 00:00:00.000000',NULL
)
-- Existing role definitions and grants belong to the installation.
ON DUPLICATE KEY UPDATE `id`=`roles`.`id`;

-- Enterprise supply and billing start empty. No public model, profile, alias,
-- provider, price or discovery evidence is manufactured by production seed.
COMMIT;

SELECT 'accounting production baseline seed complete' AS `status`;
