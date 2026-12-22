-- ============================================================
-- Bustoken Accounting 全量数据库初始化脚本
-- 唯一基线: initial_schema | MySQL 8.0+/9.0 | utf8mb4
-- 由 tools/render_schema.py 从目标 metadata 确定性生成。
-- 中文表/字段注释: tools/schema_comments_zh.py（模型 comment 优先）。
-- 此脚本只允许在空 schema 执行; 业务种子与 Demo 数据分离。
-- ============================================================

SET NAMES utf8mb4;
SET time_zone = '+00:00';
CREATE DATABASE IF NOT EXISTS `tokenplatform`
  CHARACTER SET utf8mb4 COLLATE utf8mb4_0900_ai_ci;
USE `tokenplatform`;

DROP PROCEDURE IF EXISTS `_bustoken_require_empty_schema`;
DELIMITER $$
CREATE PROCEDURE `_bustoken_require_empty_schema`()
BEGIN
  IF EXISTS (
    SELECT 1 FROM information_schema.tables
    WHERE table_schema = 'tokenplatform'
  ) THEN
    SIGNAL SQLSTATE '45000'
      SET MESSAGE_TEXT = 'initial_schema requires an empty schema';
  END IF;
END$$
DELIMITER ;
CALL `_bustoken_require_empty_schema`();
DROP PROCEDURE `_bustoken_require_empty_schema`;

SET FOREIGN_KEY_CHECKS = 0;

CREATE TABLE access_key_issuances (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	owner_user_id INTEGER NOT NULL COMMENT '所属用户ID',
	authorized_by_user_id INTEGER NOT NULL COMMENT '授权人用户ID',
	claimed_by_user_id INTEGER COMMENT '领取人用户ID',
	source_quota_account_id BIGINT NOT NULL COMMENT '来源额度账户ID',
	key_quota_account_id BIGINT NOT NULL COMMENT '密钥额度账户ID',
	allocated_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '已分配配额等值金额',
	allocation_transaction_id BIGINT NOT NULL COMMENT '分配事务ID',
	return_transaction_id BIGINT COMMENT '归还事务ID',
	claim_expires_at DATETIME(6) NOT NULL COMMENT '领取截止时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	claimed_at DATETIME(6) COMMENT '领取/认领时间',
	cancelled_at DATETIME(6) COMMENT '取消时间',
	expired_at DATETIME(6) COMMENT '实际过期时间',
	cancel_reason VARCHAR(512) COMMENT '取消原因',
	terminal_operator_user_id INTEGER COMMENT '终态操作人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_access_key_issuances PRIMARY KEY (id),
	CONSTRAINT ck_access_key_issuances_access_key_issuances_amount CHECK (allocated_quota_eq > 0),
	CONSTRAINT ck_access_key_issuances_access_key_issuances_claim_expiry CHECK (claim_expires_at > created_at),
	CONSTRAINT ck_access_key_issuances_access_key_issuances_status CHECK (status IN ('pending','claimed','cancelled','expired')),
	CONSTRAINT fk_access_key_issuances_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_access_key_issuances_allocation FOREIGN KEY(enterprise_id, allocation_transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_access_key_issuances_authorized_by_user_id_users FOREIGN KEY(authorized_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_access_key_issuances_claimed_by_user_id_users FOREIGN KEY(claimed_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_access_key_issuances_key_account FOREIGN KEY(enterprise_id, key_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_access_key_issuances_owner_user_id_users FOREIGN KEY(owner_user_id) REFERENCES users (id),
	CONSTRAINT fk_access_key_issuances_return FOREIGN KEY(enterprise_id, return_transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_access_key_issuances_source_account FOREIGN KEY(enterprise_id, source_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_access_key_issuances_terminal_operator_user_id_users FOREIGN KEY(terminal_operator_user_id) REFERENCES users (id),
	CONSTRAINT uq_access_key_issuances_access_key UNIQUE (enterprise_id, access_key_id),
	CONSTRAINT uq_access_key_issuances_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_access_key_issuances_key_account UNIQUE (enterprise_id, key_quota_account_id)
) COMMENT='访问密钥额度发放记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE access_keys (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	owner_user_id INTEGER NOT NULL COMMENT '所属用户ID',
	issuer_user_id INTEGER NOT NULL COMMENT '签发人用户ID',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	key_prefix VARCHAR(16) COMMENT '密钥前缀（明文可见段）',
	key_hash VARBINARY(64) COMMENT '密钥哈希',
	hash_version INTEGER COMMENT '哈希算法版本',
	pepper_key_id VARCHAR(128) COMMENT 'Pepper密钥ID',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	department_id INTEGER COMMENT '部门ID',
	project_id INTEGER COMMENT '项目ID',
	project_department_allocation_id BIGINT COMMENT '项目部门分配ID',
	allowed_client_types JSON NOT NULL COMMENT '允许的客户端类型(JSON)',
	request_policy JSON COMMENT '请求策略(JSON)',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	expires_at DATETIME(6) COMMENT '过期时间',
	claimed_at DATETIME(6) COMMENT '领取/认领时间',
	last_rotated_at DATETIME(6) COMMENT '最近轮换时间',
	revocation_reason VARCHAR(512) COMMENT '吊销原因',
	revoked_at DATETIME(6) COMMENT '吊销时间',
	expired_at DATETIME(6) COMMENT '实际过期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_access_keys PRIMARY KEY (id),
	CONSTRAINT ck_access_keys_access_keys_scope_subject CHECK ((scope_type = 'department' AND department_id IS NOT NULL AND project_id IS NULL AND project_department_allocation_id IS NULL) OR (scope_type = 'project' AND department_id IS NULL AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)),
	CONSTRAINT ck_access_keys_access_keys_scope_type CHECK (scope_type IN ('department','project')),
	CONSTRAINT ck_access_keys_access_keys_secret_bundle CHECK ((status = 'pending_claim' AND key_prefix IS NULL AND key_hash IS NULL AND hash_version IS NULL AND pepper_key_id IS NULL) OR (status <> 'pending_claim' AND key_prefix IS NOT NULL AND key_hash IS NOT NULL AND hash_version IS NOT NULL AND pepper_key_id IS NOT NULL)),
	CONSTRAINT ck_access_keys_access_keys_status CHECK (status IN ('pending_claim','active','disabled','revoking','revoked','expired')),
	CONSTRAINT fk_access_keys_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_access_keys_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_access_keys_issuer_user_id_users FOREIGN KEY(issuer_user_id) REFERENCES users (id),
	CONSTRAINT fk_access_keys_owner_user_id_users FOREIGN KEY(owner_user_id) REFERENCES users (id),
	CONSTRAINT fk_access_keys_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_access_keys_project_department FOREIGN KEY(enterprise_id, project_department_allocation_id) REFERENCES project_department_allocations (enterprise_id, id),
	CONSTRAINT uq_access_keys_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_access_keys_key_hash UNIQUE (key_hash)
) COMMENT='访问密钥（API Key）' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_health_hourly (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	bucket_start DATETIME(6) NOT NULL COMMENT '时间桶开始',
	bucket_end DATETIME(6) NOT NULL COMMENT '时间桶结束',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	rate_limited_count BIGINT NOT NULL COMMENT '限流次数' DEFAULT '0',
	failover_count BIGINT NOT NULL COMMENT '故障转移次数' DEFAULT '0',
	circuit_open_count BIGINT NOT NULL COMMENT '熔断打开次数' DEFAULT '0',
	quota_probe_count BIGINT NOT NULL COMMENT '额度探测次数' DEFAULT '0',
	quota_probe_error_count BIGINT NOT NULL COMMENT '额度探测失败次数' DEFAULT '0',
	latency_total_ms BIGINT NOT NULL COMMENT '累计延迟毫秒' DEFAULT '0',
	latency_max_ms BIGINT NOT NULL COMMENT '最大延迟毫秒' DEFAULT '0',
	concurrency_peak BIGINT NOT NULL COMMENT '并发峰值' DEFAULT '0',
	five_hour_utilization DECIMAL(24, 12) COMMENT '5小时窗口利用率',
	weekly_utilization DECIMAL(24, 12) COMMENT '周窗口利用率',
	monthly_utilization DECIMAL(24, 12) COMMENT '月窗口利用率',
	earliest_retry_at DATETIME(6) COMMENT '最早可重试时间',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_health_hourly PRIMARY KEY (id),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_bucket CHECK (bucket_end > bucket_start),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND rate_limited_count >= 0 AND failover_count >= 0 AND circuit_open_count >= 0 AND quota_probe_count >= 0 AND quota_probe_error_count >= 0 AND latency_total_ms >= 0 AND latency_max_ms >= 0 AND concurrency_peak >= 0),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT ck_account_health_hourly_account_health_hourly_utilization CHECK ((five_hour_utilization IS NULL OR (five_hour_utilization >= 0 AND five_hour_utilization <= 1)) AND (weekly_utilization IS NULL OR (weekly_utilization >= 0 AND weekly_utilization <= 1)) AND (monthly_utilization IS NULL OR (monthly_utilization >= 0 AND monthly_utilization <= 1))),
	CONSTRAINT fk_account_health_hourly_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_account_health_hourly_provider_account_id_provider_accounts FOREIGN KEY(provider_account_id) REFERENCES provider_accounts (id),
	CONSTRAINT uq_account_health_hourly_account UNIQUE (enterprise_id, provider_account_id, bucket_start, dimension_hash)
) COMMENT='供应商账户健康度小时聚合' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_leases (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	lease_id VARCHAR(64) NOT NULL COMMENT '租约ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	attempt_no INTEGER NOT NULL COMMENT '尝试序号',
	acquired_at DATETIME(6) NOT NULL COMMENT '获取时间',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	heartbeat_at DATETIME(6) COMMENT '心跳时间',
	released_at DATETIME(6) COMMENT '释放时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_leases PRIMARY KEY (id),
	CONSTRAINT ck_account_leases_ck_account_lease_interval CHECK (expires_at > acquired_at),
	CONSTRAINT ck_account_leases_ck_account_leases_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_account_leases_ck_account_leases_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT fk_account_leases_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT fk_account_leases_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	UNIQUE (lease_id),
	CONSTRAINT uq_account_lease_attempt UNIQUE (scope_key, request_id, attempt_no)
) COMMENT='供应商账户请求租约' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_pool_memberships (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	pool_id BIGINT NOT NULL COMMENT '账户池ID',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '1',
	priority_override INTEGER COMMENT '优先级覆盖',
	weight_override NUMERIC(12, 6) COMMENT '权重覆盖',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_pool_memberships PRIMARY KEY (id),
	CONSTRAINT ck_account_pool_memberships_ck_pool_membership_priority CHECK (priority_override IS NULL OR priority_override >= 0),
	CONSTRAINT ck_account_pool_memberships_ck_pool_membership_weight CHECK (weight_override IS NULL OR weight_override > 0),
	CONSTRAINT ck_account_pool_memberships_ck_pool_memberships_scope CHECK (scope = 'enterprise'),
	CONSTRAINT ck_account_pool_memberships_ck_pool_memberships_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT fk_account_pool_memberships_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_pool_memberships_account_scope FOREIGN KEY(account_id, provider_id, scope_key) REFERENCES provider_accounts (id, provider_id, scope_key) ON DELETE CASCADE,
	CONSTRAINT fk_pool_memberships_pool_scope FOREIGN KEY(pool_id, provider_id, scope_key) REFERENCES account_pools (id, provider_id, scope_key) ON DELETE CASCADE,
	CONSTRAINT uq_account_pool_membership UNIQUE (pool_id, account_id, scope_key)
) COMMENT='账户池成员关系' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_pools (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	routing_policy VARCHAR(32) NOT NULL COMMENT '路由策略(JSON)',
	supported_models JSON COMMENT '支持的模型列表(JSON)',
	fallback_pool_id BIGINT COMMENT '回退账户池ID',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_pools PRIMARY KEY (id),
	CONSTRAINT ck_account_pools_ck_account_pools_routing_policy CHECK (routing_policy IN ('priority','weighted','least_connections','smart')),
	CONSTRAINT ck_account_pools_ck_account_pools_scope CHECK (scope = 'enterprise'),
	CONSTRAINT ck_account_pools_ck_account_pools_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_pools_ck_account_pools_status CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_account_pools_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_account_pools_fallback_scope FOREIGN KEY(fallback_pool_id, provider_id, scope_key) REFERENCES account_pools (id, provider_id, scope_key),
	CONSTRAINT fk_account_pools_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT uq_account_pools_id_provider_scope UNIQUE (id, provider_id, scope_key),
	CONSTRAINT uq_account_pools_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_account_pools_scope_provider_code UNIQUE (scope_key, provider_id, code)
) COMMENT='供应商账户池' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_quota_observations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	source_code VARCHAR(64) NOT NULL COMMENT '数据源编码',
	fetched_at DATETIME(6) NOT NULL COMMENT '拉取时间',
	source VARCHAR(24) NOT NULL COMMENT '来源',
	raw_hash VARCHAR(128) NOT NULL COMMENT '原始载荷哈希',
	payload_redacted JSON COMMENT '脱敏后载荷(JSON)',
	success BOOL NOT NULL COMMENT '是否成功',
	error_code VARCHAR(64) COMMENT '错误码',
	latency_ms INTEGER COMMENT '延迟毫秒',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_quota_observations PRIMARY KEY (id),
	CONSTRAINT ck_account_quota_observations_ck_observation_latency CHECK (latency_ms IS NULL OR latency_ms >= 0),
	CONSTRAINT ck_account_quota_observations_ck_observation_result CHECK ((success = 1 AND error_code IS NULL) OR (success = 0 AND error_code IS NOT NULL)),
	CONSTRAINT ck_account_quota_observations_ck_observation_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_account_quota_observations_ck_observation_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_quota_observations_ck_observation_source CHECK (source IN ('active_http','response_header','manual')),
	CONSTRAINT fk_account_quota_observations_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_quota_observations_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT uq_quota_observation_evidence UNIQUE (scope_key, account_id, raw_hash, fetched_at),
	CONSTRAINT uq_quota_observations_id_scope UNIQUE (id, scope_key)
) COMMENT='账户额度观测快照' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_quota_poll_states (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	next_poll_at DATETIME(6) NOT NULL COMMENT '下次轮询时间',
	last_attempt_at DATETIME(6) COMMENT '最近尝试时间',
	last_success_at DATETIME(6) COMMENT '最近成功时间',
	consecutive_failures INTEGER NOT NULL COMMENT '连续失败次数',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	lease_owner VARCHAR(64) COMMENT '租约持有者',
	lease_expires_at DATETIME(6) COMMENT '租约过期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_quota_poll_states PRIMARY KEY (id),
	CONSTRAINT ck_account_quota_poll_states_ck_account_quota_poll_state_dcef CHECK (consecutive_failures >= 0),
	CONSTRAINT ck_account_quota_poll_states_ck_account_quota_poll_state_7941 CHECK ((lease_owner IS NULL AND lease_expires_at IS NULL) OR (lease_owner IS NOT NULL AND lease_expires_at IS NOT NULL)),
	CONSTRAINT ck_account_quota_poll_states_ck_account_quota_poll_states_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_quota_poll_states_ck_account_quota_poll_states_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT fk_account_quota_poll_states_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key) ON DELETE CASCADE,
	CONSTRAINT fk_account_quota_poll_states_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_account_quota_poll_states_account UNIQUE (account_id, scope_key)
) COMMENT='账户额度轮询状态' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_quota_windows (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	observation_id BIGINT NOT NULL COMMENT '观测记录ID',
	window_type VARCHAR(16) NOT NULL COMMENT '窗口类型',
	native_resource_code VARCHAR(128) NOT NULL COMMENT '原生资源编码',
	status VARCHAR(32) NOT NULL COMMENT '状态',
	limit_value DECIMAL(24, 12) COMMENT '上限值',
	used_value DECIMAL(24, 12) COMMENT '已用值',
	remaining_value DECIMAL(24, 12) COMMENT '剩余值',
	utilization NUMERIC(12, 10) COMMENT '利用率',
	unit VARCHAR(64) COMMENT '计量单位',
	reset_at DATETIME(6) COMMENT '重置时间',
	reset_count_cycle_id BIGINT COMMENT '可能重置计数所属订阅周期ID',
	current_cycle_reset_count INTEGER COMMENT '当前订阅周期可能重置次数',
	last_reset_marker VARCHAR(128) COMMENT '最近可能重置推断标记',
	observed_at DATETIME(6) NOT NULL COMMENT '观测时间',
	stale_at DATETIME(6) NOT NULL COMMENT '过期时间点',
	source VARCHAR(24) NOT NULL COMMENT '来源',
	quality VARCHAR(24) NOT NULL COMMENT '质量等级',
	attributes JSON NOT NULL COMMENT '扩展属性(JSON)',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_quota_windows PRIMARY KEY (id),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_percent CHECK (unit <> 'percent' OR ((limit_value IS NULL OR limit_value <= 100) AND (used_value IS NULL OR used_value <= 100) AND (remaining_value IS NULL OR remaining_value <= 100))),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_quality CHECK (quality IN ('exact','partial','derived','manual','unknown')),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_source CHECK (source IN ('active_http','response_header','manual')),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_stale_order CHECK (stale_at >= observed_at),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_status CHECK (status IN ('available','warning','exhausted','unknown','stale','credential_invalid')),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_type CHECK (window_type IN ('five_hour','weekly','monthly','balance')),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_utilization CHECK (utilization IS NULL OR (utilization >= 0 AND utilization <= 1)),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_value_unit CHECK ((limit_value IS NULL AND used_value IS NULL AND remaining_value IS NULL) OR unit IS NOT NULL),
	CONSTRAINT ck_account_quota_windows_ck_account_quota_windows_values CHECK ((limit_value IS NULL OR limit_value >= 0) AND (used_value IS NULL OR used_value >= 0) AND (remaining_value IS NULL OR remaining_value >= 0)),
	CONSTRAINT ck_account_quota_windows_reset_counter CHECK ((reset_count_cycle_id IS NULL AND current_cycle_reset_count IS NULL AND last_reset_marker IS NULL) OR (window_type = 'weekly' AND reset_count_cycle_id IS NOT NULL AND current_cycle_reset_count IS NOT NULL AND current_cycle_reset_count >= 0)),
	CONSTRAINT fk_account_quota_windows_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT fk_account_quota_windows_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_account_quota_windows_observation_scope FOREIGN KEY(observation_id, scope_key) REFERENCES account_quota_observations (id, scope_key),
	CONSTRAINT fk_account_quota_windows_reset_cycle_owner FOREIGN KEY(enterprise_id, reset_count_cycle_id) REFERENCES subscription_billing_cycles (enterprise_id, id),
	CONSTRAINT uq_account_quota_windows_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_account_quota_windows_resource UNIQUE (scope_key, account_id, window_type, native_resource_code)
) COMMENT='账户额度窗口状态' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE active_subject_daily (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	bucket_date DATE NOT NULL COMMENT '日期桶',
	subject_type VARCHAR(16) NOT NULL COMMENT '主体类型',
	subject_key VARCHAR(128) NOT NULL COMMENT '主体键',
	request_count BIGINT NOT NULL COMMENT '请求次数',
	first_activity_at DATETIME(6) NOT NULL COMMENT '首个activity时间',
	last_activity_at DATETIME(6) NOT NULL COMMENT '最近activity时间',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_active_subject_daily PRIMARY KEY (id),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_activity CHECK (last_activity_at >= first_activity_at),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_request_count CHECK (request_count > 0),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT ck_active_subject_daily_active_subject_daily_subject_type CHECK (subject_type IN ('user','access_key')),
	CONSTRAINT fk_active_subject_daily_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_active_subject_daily_subject UNIQUE (enterprise_id, bucket_date, subject_type, subject_key, dimension_hash)
) COMMENT='活跃主体日统计' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE aggregation_watermarks (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	aggregate_name VARCHAR(64) NOT NULL COMMENT '聚合名称',
	consumer_name VARCHAR(128) NOT NULL COMMENT '消费者名称',
	source_stream VARCHAR(128) NOT NULL COMMENT '来源流式',
	last_event_id VARCHAR(64) COMMENT '最近事件ID',
	last_event_occurred_at DATETIME(6) COMMENT '最近事件occurred时间',
	replay_generation INTEGER NOT NULL COMMENT '重放代数' DEFAULT '0',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_aggregation_watermarks PRIMARY KEY (id),
	CONSTRAINT ck_aggregation_watermarks_aggregation_watermarks_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_aggregation_watermarks_aggregation_watermarks_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_aggregation_watermarks_aggregation_watermarks_replay__22a6 CHECK (replay_generation >= 0),
	CONSTRAINT ck_aggregation_watermarks_aggregation_watermarks_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT fk_aggregation_watermarks_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_aggregation_watermarks_consumer_scope UNIQUE (enterprise_id, aggregate_name, consumer_name, scope_type, scope_key, filter_hash)
) COMMENT='聚合水位线' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE approval_records (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	request_id INTEGER NOT NULL COMMENT '审批请求ID',
	step_order INTEGER NOT NULL COMMENT '步骤序号',
	approver_id INTEGER NOT NULL COMMENT '审批人ID',
	action VARCHAR(32) NOT NULL COMMENT '操作：approved/rejected/returned/transferred',
	comment TEXT COMMENT '审批意见',
	transferred_to INTEGER COMMENT '转交目标用户ID',
	operator_ip VARCHAR(64) COMMENT '操作人IP地址',
	operator_ua VARCHAR(256) COMMENT '操作人客户端标识',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_approval_records PRIMARY KEY (id),
	CONSTRAINT fk_approval_records_approver_id_users FOREIGN KEY(approver_id) REFERENCES users (id),
	CONSTRAINT fk_approval_records_request_id_approval_requests FOREIGN KEY(request_id) REFERENCES approval_requests (id),
	CONSTRAINT fk_approval_records_transferred_to_users FOREIGN KEY(transferred_to) REFERENCES users (id)
) COMMENT='审批操作记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE approval_requests (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	template_id INTEGER NOT NULL COMMENT '审批模板ID',
	applicant_id INTEGER NOT NULL COMMENT '申请人ID',
	title VARCHAR(256) NOT NULL COMMENT '审批标题',
	description VARCHAR(1024) COMMENT '描述',
	biz_type VARCHAR(64) NOT NULL COMMENT '业务类型：quota_change=额度变更 budget_override=预算追加',
	biz_detail JSON COMMENT '业务详情(JSON)',
	status VARCHAR(32) NOT NULL COMMENT '状态：pending=待审批 approved=已通过 rejected=已拒绝 cancelled=已取消',
	current_step INTEGER COMMENT '当前审批步骤',
	enterprise_id INTEGER COMMENT '所属企业ID',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	completed_at DATETIME(6) COMMENT '完成时间',
	CONSTRAINT pk_approval_requests PRIMARY KEY (id),
	CONSTRAINT fk_approval_requests_applicant_id_users FOREIGN KEY(applicant_id) REFERENCES users (id),
	CONSTRAINT fk_approval_requests_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_approval_requests_template_id_approval_templates FOREIGN KEY(template_id) REFERENCES approval_templates (id)
) COMMENT='审批请求' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE approval_template_steps (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	template_id INTEGER NOT NULL COMMENT '审批模板ID',
	step_order INTEGER NOT NULL COMMENT '步骤序号',
	approver_type VARCHAR(32) NOT NULL COMMENT '审批人类型：user=指定用户 role=指定角色 department_admin=部门管理员',
	approver_value VARCHAR(128) NOT NULL COMMENT '审批人取值',
	is_parallel BOOL NOT NULL COMMENT '是否并行审批',
	timeout_hours INTEGER COMMENT '超时时间(小时)',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_approval_template_steps PRIMARY KEY (id),
	CONSTRAINT fk_approval_template_steps_template_id_approval_templates FOREIGN KEY(template_id) REFERENCES approval_templates (id),
	CONSTRAINT uq_approval_template_steps_template_order UNIQUE (template_id, step_order)
) COMMENT='审批模板步骤' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE approval_templates (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	name VARCHAR(128) NOT NULL COMMENT '模板名称',
	code VARCHAR(64) NOT NULL COMMENT '模板编码，唯一',
	description VARCHAR(512) COMMENT '描述',
	biz_type VARCHAR(64) NOT NULL COMMENT '业务类型：quota_change=额度变更 budget_override=预算追加',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用范围：system=系统级 enterprise=企业级' DEFAULT 'system',
	is_active BOOL NOT NULL COMMENT '是否启用',
	is_admin_only BOOL NOT NULL COMMENT '是否仅管理员可管理' DEFAULT '0',
	enterprise_id INTEGER COMMENT '所属企业ID',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_approval_templates PRIMARY KEY (id),
	CONSTRAINT ck_approval_templates_ck_approval_templates_scope_enterprise CHECK ((scope_type = 'system' AND enterprise_id IS NULL) OR (scope_type = 'enterprise' AND enterprise_id IS NOT NULL)),
	CONSTRAINT ck_approval_templates_ck_approval_templates_scope_type CHECK (scope_type IN ('system','enterprise')),
	CONSTRAINT fk_approval_templates_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id)
) COMMENT='审批模板' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE archive_manifests (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	record_type VARCHAR(32) NOT NULL COMMENT '记录类型',
	storage_backend VARCHAR(16) NOT NULL COMMENT '存储后端' DEFAULT 'filesystem',
	object_key TEXT NOT NULL COMMENT '对象存储键',
	object_key_hash VARBINARY(32) NOT NULL COMMENT '对象键哈希',
	file_sha256 VARBINARY(32) NOT NULL COMMENT '文件SHA256',
	content_sha256 VARBINARY(32) NOT NULL COMMENT '内容SHA256',
	record_count BIGINT NOT NULL COMMENT '记录数',
	first_record_id BIGINT NOT NULL COMMENT '首条记录ID',
	last_record_id BIGINT NOT NULL COMMENT '末条记录ID',
	source_started_at DATETIME(6) NOT NULL COMMENT '源数据开始时间',
	source_ended_at DATETIME(6) NOT NULL COMMENT '源数据结束时间',
	payload_bytes BIGINT NOT NULL COMMENT '原始载荷字节数',
	stored_bytes BIGINT NOT NULL COMMENT '存储字节数',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'completed',
	completed_at DATETIME(6) NOT NULL COMMENT '完成时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_archive_manifests PRIMARY KEY (id),
	CONSTRAINT ck_archive_manifests_archive_manifests_record_type CHECK (record_type IN ('usage_record','audit_log')),
	CONSTRAINT ck_archive_manifests_archive_manifests_sizes CHECK (record_count > 0 AND payload_bytes > 0 AND stored_bytes > 0),
	CONSTRAINT ck_archive_manifests_archive_manifests_status CHECK (status IN ('completed')),
	CONSTRAINT ck_archive_manifests_archive_manifests_storage_backend CHECK (storage_backend IN ('filesystem')),
	CONSTRAINT fk_archive_manifests_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_archive_manifests_object_key_hash UNIQUE (object_key_hash)
) COMMENT='归档清单' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_chain_heads (
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	enterprise_id INTEGER COMMENT '所属企业ID',
	last_audit_id INTEGER COMMENT '最近auditID',
	last_hash VARCHAR(64) COMMENT '最近哈希',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_audit_chain_heads PRIMARY KEY (scope_key),
	CONSTRAINT ck_audit_chain_heads_audit_chain_heads_scope CHECK ((scope_key = 'system' AND enterprise_id IS NULL) OR (scope_key = CONCAT('enterprise:', enterprise_id) AND enterprise_id IS NOT NULL)),
	CONSTRAINT fk_audit_chain_heads_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_audit_chain_heads_enterprise UNIQUE (enterprise_id)
) COMMENT='audit_chain_heads' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_compliance_report_jobs (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	report_type VARCHAR(32) NOT NULL COMMENT '报告类型',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	enterprise_id INTEGER COMMENT '所属企业ID',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	filter_snapshot JSON NOT NULL COMMENT '过滤条件快照(JSON)',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	row_count BIGINT NOT NULL COMMENT '行数',
	file_key VARCHAR(255) COMMENT '文件键',
	file_sha256 VARCHAR(64) COMMENT '文件SHA256',
	requested_by INTEGER NOT NULL COMMENT '请求人用户ID',
	expires_at DATETIME(6) COMMENT '过期时间',
	error_detail TEXT COMMENT '错误详情',
	started_at DATETIME(6) COMMENT '开始时间',
	finished_at DATETIME(6) COMMENT '结束时间',
	retry_of VARCHAR(36) COMMENT '重试来源任务ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_audit_compliance_report_jobs PRIMARY KEY (id),
	CONSTRAINT ck_audit_compliance_report_jobs_audit_compliance_reports_rows CHECK (row_count >= 0),
	CONSTRAINT ck_audit_compliance_report_jobs_audit_compliance_reports_scope CHECK ((scope_type IN ('system','platform') AND enterprise_id IS NULL) OR (scope_type = 'enterprise' AND enterprise_id IS NOT NULL)),
	CONSTRAINT ck_audit_compliance_report_jobs_audit_compliance_reports_status CHECK (status IN ('queued','running','completed','error','cancelled','expired')),
	CONSTRAINT ck_audit_compliance_report_jobs_audit_compliance_reports_type CHECK (report_type IN ('access_control','privileged_operations','risk_access')),
	CONSTRAINT fk_audit_compliance_report_jobs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_audit_compliance_report_jobs_requested_by_users FOREIGN KEY(requested_by) REFERENCES users (id),
	CONSTRAINT fk_audit_compliance_report_jobs_retry_of_audit_complianc_7089 FOREIGN KEY(retry_of) REFERENCES audit_compliance_report_jobs (id),
	CONSTRAINT uq_audit_compliance_reports_request_key UNIQUE (requested_by, idempotency_key)
) COMMENT='审计合规报告任务' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_integrity_verification_runs (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	chain_scope VARCHAR(16) NOT NULL COMMENT '链作用域',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	canonicalization_version VARCHAR(32) NOT NULL COMMENT '规范化版本',
	include_archived BOOL NOT NULL COMMENT '是否包含归档',
	start_at DATETIME(6) COMMENT '开始时间',
	end_at DATETIME(6) COMMENT '结束时间',
	scope_snapshot JSON NOT NULL COMMENT '作用域快照(JSON)',
	predecessor_hash VARCHAR(64) COMMENT '前驱哈希',
	successor_hash VARCHAR(64) COMMENT '后继哈希',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	total_records BIGINT NOT NULL COMMENT '总记录数',
	hot_records BIGINT NOT NULL COMMENT '热数据记录数',
	warm_records BIGINT NOT NULL COMMENT '温数据记录数',
	cold_records BIGINT NOT NULL COMMENT '冷数据记录数',
	broken_records BIGINT NOT NULL COMMENT '损坏记录数',
	manifest_errors BIGINT NOT NULL COMMENT '清单错误数',
	archive_read_errors BIGINT NOT NULL COMMENT '归档读取错误数',
	result_detail JSON COMMENT '结果详情(JSON)',
	error_detail TEXT COMMENT '错误详情',
	requested_by INTEGER NOT NULL COMMENT '请求人用户ID',
	started_at DATETIME(6) COMMENT '开始时间',
	finished_at DATETIME(6) COMMENT '结束时间',
	retry_of VARCHAR(36) COMMENT '重试来源任务ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_audit_integrity_verification_runs PRIMARY KEY (id),
	CONSTRAINT ck_audit_integrity_verification_runs_audit_integrity_runs_counts CHECK (total_records >= 0 AND hot_records >= 0 AND warm_records >= 0 AND cold_records >= 0 AND broken_records >= 0 AND manifest_errors >= 0 AND archive_read_errors >= 0),
	CONSTRAINT ck_audit_integrity_verification_runs_audit_integrity_runs_range CHECK (end_at IS NULL OR start_at IS NULL OR end_at > start_at),
	CONSTRAINT ck_audit_integrity_verification_runs_audit_integrity_runs_scope CHECK ((chain_scope = 'system' AND enterprise_id IS NULL) OR (chain_scope = 'enterprise' AND enterprise_id IS NOT NULL)),
	CONSTRAINT ck_audit_integrity_verification_runs_audit_integrity_runs_status CHECK (status IN ('queued','running','passed','failed','incomplete','error','cancelled')),
	CONSTRAINT fk_audit_integrity_verification_runs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_audit_integrity_verification_runs_requested_by_users FOREIGN KEY(requested_by) REFERENCES users (id),
	CONSTRAINT fk_audit_integrity_verification_runs_retry_of_audit_inte_b2e6 FOREIGN KEY(retry_of) REFERENCES audit_integrity_verification_runs (id),
	CONSTRAINT uq_audit_integrity_runs_request_key UNIQUE (requested_by, idempotency_key)
) COMMENT='审计完整性校验运行记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_logs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	user_id INTEGER COMMENT '操作用户ID',
	action VARCHAR(64) NOT NULL COMMENT '操作类型',
	target_type VARCHAR(64) COMMENT '操作目标类型',
	target_id INTEGER COMMENT '操作目标ID',
	detail JSON COMMENT '操作详情(JSON)',
	ip_address VARCHAR(64) COMMENT '操作IP',
	user_agent VARCHAR(256) COMMENT '客户端标识(User-Agent)',
	response_status INTEGER COMMENT 'HTTP响应状态码',
	response_time_ms INTEGER COMMENT '响应耗时(毫秒)',
	trace_id VARCHAR(64) COMMENT '链路追踪ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	is_privileged BOOL NOT NULL COMMENT '是否特权操作',
	resource_type VARCHAR(64) COMMENT '受影响资源类型',
	resource_id VARCHAR(128) COMMENT '受影响资源ID',
	action_detail TEXT COMMENT '操作详情描述(人类可读)',
	comment TEXT COMMENT '操作注释',
	prev_hash VARCHAR(64) COMMENT '前一条日志哈希(SHA-256)',
	log_hash VARCHAR(64) COMMENT '本条日志哈希(SHA-256)',
	canonicalization_version VARCHAR(32) NOT NULL COMMENT '哈希载荷规范版本' DEFAULT 'audit-hash-v3',
	CONSTRAINT pk_audit_logs PRIMARY KEY (id),
	CONSTRAINT fk_audit_logs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_audit_logs_user_id_users FOREIGN KEY(user_id) REFERENCES users (id)
) COMMENT='审计日志' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_logs_archive (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	user_id INTEGER COMMENT '操作用户ID',
	action VARCHAR(64) NOT NULL COMMENT '操作类型',
	target_type VARCHAR(64) COMMENT '操作目标类型',
	target_id INTEGER COMMENT '操作目标ID',
	detail JSON COMMENT '操作详情(JSON)',
	ip_address VARCHAR(64) COMMENT '操作IP',
	user_agent VARCHAR(256) COMMENT '客户端标识(User-Agent)',
	response_status INTEGER COMMENT 'HTTP响应状态码',
	response_time_ms INTEGER COMMENT '响应耗时(毫秒)',
	trace_id VARCHAR(64) COMMENT '链路追踪ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	created_at DATETIME(6) COMMENT '原始创建时间',
	is_privileged BOOL NOT NULL COMMENT '是否特权操作',
	resource_type VARCHAR(64) COMMENT '受影响资源类型',
	resource_id VARCHAR(128) COMMENT '受影响资源ID',
	action_detail TEXT COMMENT '操作详情描述(人类可读)',
	comment TEXT COMMENT '操作注释',
	prev_hash VARCHAR(64) COMMENT '前一条日志哈希(SHA-256)',
	log_hash VARCHAR(64) COMMENT '本条日志哈希(SHA-256)',
	canonicalization_version VARCHAR(32) NOT NULL COMMENT '哈希载荷规范版本' DEFAULT 'audit-hash-v3',
	archive_date DATETIME(6) COMMENT '归档时间' DEFAULT CURRENT_TIMESTAMP(6),
	storage_tier VARCHAR(16) NOT NULL COMMENT '存储层级' DEFAULT 'warm',
	manifest_id VARCHAR(36) COMMENT '冷存储清单ID',
	payload_sha256 VARBINARY(32) COMMENT '完整归档载荷摘要',
	cold_exported_at DATETIME(6) COMMENT '冷存储导出时间',
	CONSTRAINT pk_audit_logs_archive PRIMARY KEY (id),
	CONSTRAINT ck_audit_logs_archive_audit_logs_archive_manifest CHECK (
            (
                storage_tier = 'warm'
                AND manifest_id IS NULL
                AND payload_sha256 IS NULL
                AND cold_exported_at IS NULL
            )
            OR
            (
                storage_tier = 'cold'
                AND manifest_id IS NOT NULL
                AND payload_sha256 IS NOT NULL
                AND cold_exported_at IS NOT NULL
            )
            ),
	CONSTRAINT ck_audit_logs_archive_audit_logs_archive_storage_tier CHECK (storage_tier IN ('warm','cold')),
	CONSTRAINT fk_audit_logs_archive_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_audit_logs_archive_manifest_id_archive_manifests FOREIGN KEY(manifest_id) REFERENCES archive_manifests (id),
	CONSTRAINT fk_audit_logs_archive_user_id_users FOREIGN KEY(user_id) REFERENCES users (id)
) COMMENT='审计日志归档' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE audit_outbox_events (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	event_id VARCHAR(64) NOT NULL COMMENT '事件ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	payload_version INTEGER NOT NULL COMMENT '载荷版本' DEFAULT '1',
	payload JSON NOT NULL COMMENT '载荷(JSON)',
	available_at DATETIME(6) NOT NULL COMMENT '可用时间',
	published_at DATETIME(6) COMMENT '发布时间',
	processed_at DATETIME(6) COMMENT 'processed时间',
	audit_log_id INTEGER COMMENT 'auditlogID',
	publish_attempts INTEGER NOT NULL COMMENT '发布尝试次数' DEFAULT '0',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_audit_outbox_events PRIMARY KEY (id),
	CONSTRAINT ck_audit_outbox_events_audit_outbox_payload_version CHECK (payload_version > 0),
	CONSTRAINT ck_audit_outbox_events_audit_outbox_processing_order CHECK (processed_at IS NULL OR published_at IS NOT NULL),
	CONSTRAINT ck_audit_outbox_events_audit_outbox_publication_order CHECK (published_at IS NULL OR published_at >= created_at),
	CONSTRAINT ck_audit_outbox_events_audit_outbox_publish_attempts CHECK (publish_attempts >= 0),
	CONSTRAINT fk_audit_outbox_events_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_audit_outbox_events_event UNIQUE (event_id)
) COMMENT='audit_outbox_events' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE background_task_runs (
	idempotency_key VARCHAR(256) NOT NULL COMMENT '幂等键',
	task_name VARCHAR(128) NOT NULL COMMENT '任务名称',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	claim_token VARCHAR(64) COMMENT '任务领取令牌',
	claim_expires_at DATETIME(6) COMMENT '领取截止时间',
	result JSON COMMENT '成功执行结果',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_background_task_runs PRIMARY KEY (idempotency_key),
	CONSTRAINT ck_background_task_runs_background_task_claim CHECK ((status = 'running' AND claim_token IS NOT NULL AND claim_expires_at IS NOT NULL) OR (status <> 'running' AND claim_token IS NULL AND claim_expires_at IS NULL)),
	CONSTRAINT ck_background_task_runs_background_task_status CHECK (status IN ('pending','running','succeeded'))
) COMMENT='后台任务执行凭据' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE brand_assets (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope_key VARCHAR(96) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	asset_type VARCHAR(32) NOT NULL COMMENT '资产类型',
	storage_key VARCHAR(255) NOT NULL COMMENT '存储键',
	mime_type VARCHAR(32) NOT NULL COMMENT 'MIME类型',
	byte_size BIGINT NOT NULL COMMENT '字节大小',
	width INTEGER NOT NULL COMMENT '宽度',
	height INTEGER NOT NULL COMMENT '高度',
	sha256 VARCHAR(64) NOT NULL COMMENT 'SHA256哈希',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_by INTEGER NOT NULL COMMENT '创建人ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	retired_at DATETIME(6) COMMENT 'retired时间',
	CONSTRAINT pk_brand_assets PRIMARY KEY (id),
	CONSTRAINT ck_brand_assets_brand_assets_dimensions CHECK (byte_size > 0 AND width > 0 AND height > 0),
	CONSTRAINT ck_brand_assets_brand_assets_status CHECK (status IN ('ready','active','retired')),
	CONSTRAINT ck_brand_assets_brand_assets_type CHECK (asset_type IN ('logo','favicon','login_background')),
	CONSTRAINT fk_brand_assets_created_by_users FOREIGN KEY(created_by) REFERENCES users (id),
	CONSTRAINT fk_brand_assets_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_brand_assets_storage_key UNIQUE (storage_key)
) COMMENT='品牌资产文件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE brand_profile_versions (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	profile_id INTEGER NOT NULL COMMENT '档案ID',
	version_no INTEGER NOT NULL COMMENT '版本号',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	display_name VARCHAR(128) NOT NULL COMMENT '显示名称',
	login_tagline VARCHAR(256) COMMENT '登录页标语',
	primary_color VARCHAR(7) NOT NULL COMMENT '主色',
	secondary_color VARCHAR(7) NOT NULL COMMENT '辅色',
	copyright_text VARCHAR(512) COMMENT '版权文案',
	support_url VARCHAR(512) COMMENT '支持链接',
	logo_asset_id INTEGER COMMENT 'Logo资产ID',
	login_background_asset_id INTEGER COMMENT '登录background资产ID',
	favicon_asset_id INTEGER COMMENT '图标资产ID',
	edit_idempotency_key VARCHAR(128) COMMENT 'edit幂等键',
	publish_idempotency_key VARCHAR(128) COMMENT 'publish幂等键',
	publish_note VARCHAR(512) COMMENT '发布说明',
	created_by INTEGER NOT NULL COMMENT '创建人ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	published_by INTEGER COMMENT '发布由',
	published_at DATETIME(6) COMMENT '发布时间',
	CONSTRAINT pk_brand_profile_versions PRIMARY KEY (id),
	CONSTRAINT ck_brand_profile_versions_brand_versions_number CHECK (version_no > 0),
	CONSTRAINT ck_brand_profile_versions_brand_versions_status CHECK (status IN ('draft','published')),
	CONSTRAINT fk_brand_profile_versions_created_by_users FOREIGN KEY(created_by) REFERENCES users (id),
	CONSTRAINT fk_brand_profile_versions_favicon_asset_id_brand_assets FOREIGN KEY(favicon_asset_id) REFERENCES brand_assets (id),
	CONSTRAINT fk_brand_profile_versions_login_background_asset_id_brand_assets FOREIGN KEY(login_background_asset_id) REFERENCES brand_assets (id),
	CONSTRAINT fk_brand_profile_versions_logo_asset_id_brand_assets FOREIGN KEY(logo_asset_id) REFERENCES brand_assets (id),
	CONSTRAINT fk_brand_profile_versions_profile_id_brand_profiles FOREIGN KEY(profile_id) REFERENCES brand_profiles (id),
	CONSTRAINT fk_brand_profile_versions_published_by_users FOREIGN KEY(published_by) REFERENCES users (id),
	CONSTRAINT uq_brand_versions_number UNIQUE (profile_id, version_no)
) COMMENT='品牌配置版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE brand_profiles (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope_key VARCHAR(96) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	brand_slug VARCHAR(96) COMMENT '品牌标识slug',
	active_version_id INTEGER COMMENT '当前生效版本ID',
	draft_version_id INTEGER COMMENT '草稿版本ID',
	revision INTEGER NOT NULL COMMENT '修订号',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_brand_profiles PRIMARY KEY (id),
	CONSTRAINT ck_brand_profiles_brand_profiles_revision CHECK (revision >= 0),
	CONSTRAINT ck_brand_profiles_brand_profiles_scope CHECK ((scope_type = 'platform' AND enterprise_id IS NULL) OR (scope_type = 'enterprise' AND enterprise_id IS NOT NULL)),
	CONSTRAINT fk_brand_profiles_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_brand_profiles_scope_key UNIQUE (scope_key),
	CONSTRAINT uq_brand_profiles_slug UNIQUE (brand_slug)
) COMMENT='品牌配置档案' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE cel_rules (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	name VARCHAR(100) NOT NULL COMMENT '名称',
	description TEXT COMMENT '描述',
	expression TEXT NOT NULL COMMENT '表达式',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	action VARCHAR(16) NOT NULL COMMENT '操作类型',
	severity VARCHAR(16) NOT NULL COMMENT '严重级别：info/warning/critical',
	priority INTEGER NOT NULL COMMENT '优先级',
	enabled BOOL NOT NULL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_cel_rules PRIMARY KEY (id),
	CONSTRAINT fk_cel_rules_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uk_cel_rule_enterprise_name UNIQUE (enterprise_id, name)
) COMMENT='CEL 规则' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_detection_rules (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	name VARCHAR(100) NOT NULL COMMENT '名称',
	description TEXT COMMENT '描述',
	rule_type VARCHAR(16) NOT NULL COMMENT '规则类型：regex/keyword/position',
	pattern TEXT NOT NULL COMMENT '匹配模式',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	action VARCHAR(16) NOT NULL COMMENT '操作类型',
	replacement VARCHAR(200) NOT NULL COMMENT '替换内容',
	category VARCHAR(64) COMMENT '分类',
	severity VARCHAR(16) NOT NULL COMMENT '严重级别：info/warning/critical',
	priority INTEGER NOT NULL COMMENT '优先级',
	enabled BOOL NOT NULL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_content_detection_rules PRIMARY KEY (id),
	CONSTRAINT fk_content_detection_rules_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uk_content_detection_enterprise_name UNIQUE (enterprise_id, name)
) COMMENT='内容检测规则' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_event_chain_heads (
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID' AUTO_INCREMENT,
	chain_id VARCHAR(32) NOT NULL COMMENT 'chainID',
	baseline_event_id BIGINT NOT NULL COMMENT 'baseline事件ID',
	genesis_hash VARCHAR(64) NOT NULL COMMENT 'genesis哈希',
	last_sequence BIGINT NOT NULL COMMENT '最近sequence' DEFAULT '0',
	last_hash VARCHAR(64) NOT NULL COMMENT '最近哈希',
	checkpoint_sequence BIGINT COMMENT 'checkpoint_sequence',
	checkpoint_at DATETIME(6) COMMENT 'checkpoint时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_content_event_chain_heads PRIMARY KEY (enterprise_id),
	UNIQUE (chain_id)
) COMMENT='内容证据企业哈希链头与历史边界' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_review_calls (
	id VARCHAR(32) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	purpose VARCHAR(16) NOT NULL COMMENT 'purpose',
	context_id VARCHAR(64) NOT NULL COMMENT 'contextID',
	request_id VARCHAR(64) COMMENT '请求ID',
	stage VARCHAR(16) NOT NULL COMMENT '阶段',
	policy_source VARCHAR(16) NOT NULL COMMENT '策略来源',
	policy_version INTEGER COMMENT '策略版本',
	policy_hash VARCHAR(64) NOT NULL COMMENT '策略哈希',
	request_digest VARCHAR(64) NOT NULL COMMENT '请求摘要',
	account_pool_id BIGINT NOT NULL COMMENT '账户池ID',
	provider_account_id BIGINT NOT NULL COMMENT '供应商账户ID',
	provider_model_id BIGINT NOT NULL COMMENT '供应商模型ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	provider_id BIGINT NOT NULL COMMENT '供应商ID',
	endpoint_identity VARCHAR(64) NOT NULL COMMENT 'endpoint身份',
	binding_id BIGINT NOT NULL COMMENT '绑定ID',
	remote_model VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL COMMENT 'remote模型',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'started',
	decision VARCHAR(16) COMMENT '决策结果',
	error_type VARCHAR(64) COMMENT '错误类型',
	http_status INTEGER COMMENT 'HTTP状态码',
	input_tokens BIGINT COMMENT '输入Token数',
	output_tokens BIGINT COMMENT '输出Token数',
	usage_quality VARCHAR(16) NOT NULL COMMENT '用量质量' DEFAULT 'unknown',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	finished_at DATETIME(6) COMMENT '结束时间',
	CONSTRAINT pk_content_review_calls PRIMARY KEY (id),
	CONSTRAINT ck_content_review_calls_input_tokens CHECK (input_tokens IS NULL OR input_tokens >= 0),
	CONSTRAINT ck_content_review_calls_output_tokens CHECK (output_tokens IS NULL OR output_tokens >= 0),
	CONSTRAINT ck_content_review_calls_purpose CHECK (purpose IN ('runtime','preview','evaluation')),
	CONSTRAINT ck_content_review_calls_status CHECK (status IN ('started','success','error','interrupted')),
	CONSTRAINT ck_content_review_calls_usage_quality CHECK (usage_quality IN ('known','partial','unknown','invalid'))
) COMMENT='内部内容审核调用及用量（不计入客户账单）' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_safety_policies (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	enabled BOOL NOT NULL COMMENT '是否启用',
	input_validation_enabled BOOL NOT NULL COMMENT '输入校验启用',
	output_validation_enabled BOOL NOT NULL COMMENT '输出校验启用',
	regex_enabled BOOL NOT NULL COMMENT '是否启用正则',
	local_llm_enabled BOOL NOT NULL COMMENT '本地llm启用',
	cel_enabled BOOL NOT NULL COMMENT '是否启用CEL',
	cloud_enabled BOOL NOT NULL COMMENT '是否启用云检测',
	default_action VARCHAR(16) NOT NULL COMMENT '默认动作',
	local_account_pool_id BIGINT COMMENT '本地账户池ID',
	local_collection_id BIGINT COMMENT '本地collectionID',
	system_prompt TEXT NOT NULL COMMENT '系统提示词',
	review_prompt TEXT NOT NULL COMMENT '审核提示词',
	llm_temperature FLOAT NOT NULL COMMENT 'LLM温度参数',
	llm_max_tokens INTEGER NOT NULL COMMENT 'llm最大Token数',
	llm_timeout_ms INTEGER NOT NULL COMMENT 'llm超时毫秒',
	llm_failure_mode VARCHAR(16) NOT NULL COMMENT 'llm失败模式',
	cloud_combine_strategy VARCHAR(16) NOT NULL COMMENT '云/本地结果合并策略',
	cloud_failure_mode VARCHAR(16) NOT NULL COMMENT '云检测失败策略',
	stream_validation_mode VARCHAR(16) NOT NULL COMMENT '流式校验模式',
	max_content_chars INTEGER NOT NULL COMMENT '最大内容chars',
	active_version INTEGER NOT NULL COMMENT '活跃版本' DEFAULT '0',
	cache_version INTEGER NOT NULL COMMENT '缓存版本' DEFAULT '0',
	draft_revision INTEGER NOT NULL COMMENT '草稿修订号' DEFAULT '0',
	draft_snapshot JSON COMMENT '草稿快照(JSON)',
	published_snapshot JSON COMMENT '发布快照(JSON)',
	version_history JSON COMMENT '版本历史(JSON)',
	last_publish_key VARCHAR(128) COMMENT '最近publish键',
	last_published_at DATETIME(6) COMMENT '最近发布时间',
	last_cache_refresh_at DATETIME(6) COMMENT '最近缓存刷新时间',
	cache_refresh_error TEXT COMMENT '缓存刷新错误',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_content_safety_policies PRIMARY KEY (id),
	CONSTRAINT ck_content_safety_policies_ck_content_safety_policy_loca_91dd CHECK ((local_account_pool_id IS NULL AND local_collection_id IS NULL) OR (local_account_pool_id IS NOT NULL AND local_collection_id IS NOT NULL)),
	CONSTRAINT fk_content_safety_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_content_safety_policies_local_account_pool_id_account_pools FOREIGN KEY(local_account_pool_id) REFERENCES account_pools (id),
	CONSTRAINT fk_content_safety_policies_local_collection_id_model_collections FOREIGN KEY(local_collection_id) REFERENCES model_collections (id),
	CONSTRAINT uk_content_safety_policy_enterprise UNIQUE (enterprise_id)
) COMMENT='内容安全策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_safety_provider_configs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	credential_id BIGINT COMMENT '凭证ID',
	provider VARCHAR(32) NOT NULL COMMENT '供应商',
	public_config JSON COMMENT '公钥配置(JSON)',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '0',
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_content_safety_provider_configs PRIMARY KEY (id),
	CONSTRAINT ck_content_safety_provider_configs_content_safety_provid_b4fc CHECK (CHAR_LENGTH(provider) > 0),
	CONSTRAINT fk_content_safety_provider_configs_credential_owner FOREIGN KEY(credential_id, enterprise_id) REFERENCES credentials (id, enterprise_id),
	CONSTRAINT fk_content_safety_provider_configs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id) ON DELETE CASCADE,
	CONSTRAINT uq_content_safety_provider_configs_enterprise_provider UNIQUE (enterprise_id, provider)
) COMMENT='内容安全供应商配置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE content_validation_events (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	user_id INTEGER COMMENT '用户ID',
	access_key_id BIGINT COMMENT '访问密钥ID',
	event_uid VARCHAR(32) COMMENT '事件uid',
	chain_version INTEGER COMMENT 'chain版本',
	chain_id VARCHAR(32) COMMENT 'chainID',
	chain_sequence BIGINT COMMENT 'chain_sequence',
	previous_event_hash VARCHAR(64) COMMENT 'previous事件哈希',
	event_hash VARCHAR(64) COMMENT '事件哈希',
	request_id VARCHAR(64) COMMENT '请求ID',
	protocol_type VARCHAR(32) COMMENT '协议类型',
	request_model VARCHAR(128) COMMENT '请求模型',
	stage VARCHAR(16) NOT NULL COMMENT '阶段',
	tier VARCHAR(32) NOT NULL COMMENT '层级',
	event_type VARCHAR(64) NOT NULL COMMENT '事件类型',
	rule_id BIGINT COMMENT '规则ID',
	provider VARCHAR(32) COMMENT '供应商',
	decision VARCHAR(16) COMMENT '决策结果',
	action VARCHAR(16) NOT NULL COMMENT '操作类型',
	severity VARCHAR(16) COMMENT '严重级别：info/warning/critical',
	content_hash VARCHAR(64) COMMENT '内容哈希',
	masked_excerpt TEXT COMMENT '脱敏摘录',
	matched_paths JSON COMMENT '命中路径(JSON)',
	llm_sensitive BOOL COMMENT '是否LLM敏感',
	llm_response_json JSON COMMENT 'llm响应JSON',
	provider_response_json JSON COMMENT '供应商响应JSON',
	latency_ms INTEGER COMMENT '延迟毫秒',
	error_code VARCHAR(64) COMMENT '错误码',
	error_message TEXT COMMENT '错误信息',
	metadata_json JSON COMMENT '元数据JSON',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_content_validation_events PRIMARY KEY (id),
	CONSTRAINT uq_content_event_chain_sequence UNIQUE (enterprise_id, chain_sequence),
	CONSTRAINT uq_content_event_uid UNIQUE (event_uid)
) COMMENT='内容校验事件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE credential_secret_envelopes (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	credential_id BIGINT NOT NULL COMMENT '凭证ID',
	secret_purpose VARCHAR(32) NOT NULL COMMENT '密钥用途',
	encryption_version INTEGER NOT NULL COMMENT '加密版本',
	algorithm VARCHAR(32) NOT NULL COMMENT '算法',
	key_provider VARCHAR(32) NOT NULL COMMENT '键供应商',
	key_id VARCHAR(255) NOT NULL COMMENT '键ID',
	ciphertext BLOB NOT NULL COMMENT '密文',
	nonce VARBINARY(32) NOT NULL COMMENT '一次性随机数',
	wrapped_dek BLOB NOT NULL COMMENT '封装后的数据密钥',
	aad_version INTEGER NOT NULL COMMENT '附加认证数据版本',
	aad_digest VARBINARY(32) NOT NULL COMMENT '附加认证数据摘要',
	fingerprint_key_id VARCHAR(255) NOT NULL COMMENT 'fingerprint键ID',
	secret_fingerprint VARBINARY(64) NOT NULL COMMENT '密钥指纹',
	migrated_from VARCHAR(32) NOT NULL COMMENT '迁移来源',
	migration_batch_id VARCHAR(64) COMMENT 'migration批次ID',
	encrypted_at DATETIME(6) NOT NULL COMMENT '加密时间',
	rewrapped_at DATETIME(6) COMMENT 'rewrapped时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_credential_secret_envelopes PRIMARY KEY (id),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_40a7 CHECK (OCTET_LENGTH(aad_digest) = 32),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_1a29 CHECK (aad_version > 0),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_65a9 CHECK (algorithm = 'AES-256-GCM'),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_9666 CHECK (encryption_version > 0),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_b596 CHECK (CHAR_LENGTH(TRIM(fingerprint_key_id)) > 0),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_0aac CHECK (migrated_from IN ('native_v2','fernet_v1','plaintext_legacy')),
	CONSTRAINT ck_credential_secret_envelopes_credential_secret_envelop_fecb CHECK ((scope_key = 'system' AND enterprise_id IS NULL) OR (enterprise_id IS NOT NULL AND scope_key = CONCAT('enterprise:', enterprise_id))),
	CONSTRAINT fk_credential_secret_envelopes_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_credential_secret_envelopes_owner FOREIGN KEY(credential_id, scope_key) REFERENCES credentials (id, scope_key) ON DELETE CASCADE,
	CONSTRAINT uq_credential_secret_envelopes_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_credential_secret_envelopes_purpose UNIQUE (credential_id, secret_purpose)
) COMMENT='凭证密文信封' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE credentials (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	domain VARCHAR(64) NOT NULL COMMENT '域名',
	label VARCHAR(128) NOT NULL COMMENT '标签',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	last_verified_at DATETIME(6) COMMENT '最近已验证时间',
	disabled_reason VARCHAR(255) COMMENT '停用原因',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_credentials PRIMARY KEY (id),
	CONSTRAINT ck_credentials_credentials_domain CHECK (domain IN ('provider','employee_sso','oa','content_safety','notification','system','integration')),
	CONSTRAINT ck_credentials_credentials_label CHECK (CHAR_LENGTH(label) > 0),
	CONSTRAINT ck_credentials_credentials_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_credentials_credentials_scope_enterprise CHECK ((scope = 'system' AND enterprise_id IS NULL AND scope_key = 'system') OR (scope = 'enterprise' AND enterprise_id IS NOT NULL AND scope_key = CONCAT('enterprise:', enterprise_id))),
	CONSTRAINT ck_credentials_credentials_status CHECK (status IN ('active','disabled','reauth_required','unreadable','revoked')),
	CONSTRAINT fk_credentials_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_credentials_id_enterprise UNIQUE (id, enterprise_id),
	CONSTRAINT uq_credentials_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_credentials_scope_domain_label UNIQUE (scope_key, domain, label)
) COMMENT='通用凭证' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE delivery_tests (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	requested_by_user_id INTEGER NOT NULL COMMENT 'requested由用户ID',
	notification_channel_id BIGINT COMMENT '通知渠道ID',
	export_schedule_id BIGINT COMMENT '导出计划ID',
	test_type VARCHAR(24) NOT NULL COMMENT '测试类型',
	channel_type VARCHAR(16) NOT NULL COMMENT '渠道类型',
	target_masked VARCHAR(255) NOT NULL COMMENT '目标掩码',
	target_hash VARBINARY(32) NOT NULL COMMENT '目标哈希',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	correlation_id VARCHAR(64) NOT NULL COMMENT '关联ID',
	stages JSON NOT NULL COMMENT '阶段列表(JSON)',
	result_redacted JSON COMMENT '脱敏结果(JSON)',
	failure_code VARCHAR(64) COMMENT '失败码',
	failure_detail TEXT COMMENT '失败详情(JSON)',
	retryable BOOL NOT NULL COMMENT '是否可重试' DEFAULT '0',
	duration_ms INTEGER COMMENT '耗时毫秒',
	completed_at DATETIME(6) COMMENT '完成时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_delivery_tests PRIMARY KEY (id),
	CONSTRAINT ck_delivery_tests_delivery_tests_status CHECK (status IN ('running','succeeded','failed')),
	CONSTRAINT ck_delivery_tests_delivery_tests_type CHECK (test_type IN ('channel','channel_draft','schedule','schedule_draft')),
	CONSTRAINT fk_delivery_tests_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_delivery_tests_requested_by_user_id_users FOREIGN KEY(requested_by_user_id) REFERENCES users (id),
	UNIQUE (correlation_id)
) COMMENT='告警投递测试' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE departments (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	parent_department_id INTEGER COMMENT '父级部门ID',
	admin_user_id INTEGER COMMENT '部门管理员用户ID',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_departments PRIMARY KEY (id),
	CONSTRAINT ck_departments_departments_status CHECK (status IN ('active','disabled','archived')),
	CONSTRAINT fk_departments_admin_user_id_users FOREIGN KEY(admin_user_id) REFERENCES users (id),
	CONSTRAINT fk_departments_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_departments_enterprise_parent FOREIGN KEY(enterprise_id, parent_department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT uq_departments_enterprise_code UNIQUE (enterprise_id, code),
	CONSTRAINT uq_departments_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='部门' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE employee_oauth_identities (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	user_id INTEGER NOT NULL COMMENT '用户ID',
	sso_config_id INTEGER NOT NULL COMMENT 'SSO配置ID',
	subject VARCHAR(255) NOT NULL COMMENT '主体',
	email VARCHAR(255) COMMENT '邮箱',
	bound_at DATETIME(6) NOT NULL COMMENT '绑定时间' DEFAULT CURRENT_TIMESTAMP(6),
	last_verified_at DATETIME(6) NOT NULL COMMENT '最近已验证时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_employee_oauth_identities PRIMARY KEY (id),
	CONSTRAINT fk_employee_oauth_identities_sso_config_id_sso_configs FOREIGN KEY(sso_config_id) REFERENCES sso_configs (id) ON DELETE CASCADE,
	CONSTRAINT fk_employee_oauth_identities_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	CONSTRAINT uq_employee_oauth_config_subject UNIQUE (sso_config_id, subject),
	CONSTRAINT uq_employee_oauth_config_user UNIQUE (sso_config_id, user_id)
) COMMENT='员工 OAuth 身份绑定' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_alert_deliveries (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	alert_event_id BIGINT NOT NULL COMMENT '告警事件ID',
	recipient_user_id INTEGER NOT NULL COMMENT '接收人用户ID',
	notification_channel_id BIGINT COMMENT '通知渠道ID',
	delivery_key VARCHAR(160) NOT NULL COMMENT '投递幂等键',
	channel_type VARCHAR(16) NOT NULL COMMENT '渠道类型',
	notification_kind VARCHAR(16) NOT NULL COMMENT '通知种类',
	recipient_snapshot JSON NOT NULL COMMENT '接收人快照(JSON)',
	payload_redacted JSON NOT NULL COMMENT '脱敏后载荷(JSON)',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	attempt_count INTEGER NOT NULL COMMENT '尝试数量' DEFAULT '0',
	next_attempt_at DATETIME(6) COMMENT '下次尝试时间',
	claimed_at DATETIME(6) COMMENT '领取/认领时间',
	sent_at DATETIME(6) COMMENT 'sent时间',
	failure_code VARCHAR(64) COMMENT '失败码',
	response_metadata_redacted JSON COMMENT '响应元数据脱敏',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_enterprise_alert_deliveries PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_alert_deliveries_enterprise_alert_deliveri_2d42 CHECK (attempt_count >= 0),
	CONSTRAINT ck_enterprise_alert_deliveries_enterprise_alert_deliveri_62db CHECK (channel_type IN ('in_app','email')),
	CONSTRAINT ck_enterprise_alert_deliveries_enterprise_alert_deliveries_kind CHECK (notification_kind IN ('opened','reminder','recovered')),
	CONSTRAINT ck_enterprise_alert_deliveries_enterprise_alert_deliveri_3f1a CHECK (status IN ('pending','claimed','sent','failed','suppressed')),
	CONSTRAINT fk_enterprise_alert_deliveries_channel FOREIGN KEY(notification_channel_id, enterprise_id) REFERENCES notification_channels (id, enterprise_id),
	CONSTRAINT fk_enterprise_alert_deliveries_event FOREIGN KEY(enterprise_id, alert_event_id) REFERENCES enterprise_alert_events (enterprise_id, id) ON DELETE CASCADE,
	CONSTRAINT fk_enterprise_alert_deliveries_user FOREIGN KEY(enterprise_id, recipient_user_id) REFERENCES users (enterprise_id, id),
	CONSTRAINT uq_enterprise_alert_deliveries_key UNIQUE (enterprise_id, delivery_key),
	CONSTRAINT uq_enterprise_alert_deliveries_owner UNIQUE (enterprise_id, id)
) COMMENT='企业告警投递记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_alert_events (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	policy_id BIGINT NOT NULL COMMENT '策略ID',
	scenario_code VARCHAR(64) NOT NULL COMMENT '场景编码',
	subject_type VARCHAR(32) NOT NULL COMMENT '主体类型',
	subject_key VARCHAR(160) NOT NULL COMMENT '主体键',
	fingerprint VARBINARY(32) NOT NULL COMMENT '指纹',
	title VARCHAR(255) NOT NULL COMMENT '标题',
	message TEXT NOT NULL COMMENT '消息内容',
	evidence JSON NOT NULL COMMENT '证据(JSON)',
	data_observed_at DATETIME(6) COMMENT 'data观测时间',
	severity VARCHAR(16) NOT NULL COMMENT '严重级别：info/warning/critical',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	occurrence_count BIGINT NOT NULL COMMENT 'occurrence数量' DEFAULT '1',
	first_seen_at DATETIME(6) NOT NULL COMMENT '首个seen时间',
	last_seen_at DATETIME(6) NOT NULL COMMENT '最近seen时间',
	opened_at DATETIME(6) NOT NULL COMMENT 'opened时间',
	acknowledged_at DATETIME(6) COMMENT '确认时间',
	acknowledged_by_user_id INTEGER COMMENT '确认人用户ID',
	resolved_at DATETIME(6) COMMENT '已解析时间',
	resolution_reason VARCHAR(255) COMMENT '解析原因',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_enterprise_alert_events PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_ack_order CHECK (acknowledged_at IS NULL OR acknowledged_at >= opened_at),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_lifecycle CHECK ((status = 'open' AND acknowledged_at IS NULL AND resolved_at IS NULL) OR (status = 'ack' AND acknowledged_at IS NOT NULL AND resolved_at IS NULL) OR (status = 'resolved' AND resolved_at IS NOT NULL)),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_occur_c573 CHECK (occurrence_count > 0),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_resolve_order CHECK (resolved_at IS NULL OR resolved_at >= opened_at),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_seen_order CHECK (last_seen_at >= first_seen_at),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_severity CHECK (severity IN ('info','warning','critical')),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_status CHECK (status IN ('open','ack','resolved')),
	CONSTRAINT ck_enterprise_alert_events_enterprise_alert_events_subject_type CHECK (subject_type IN ('enterprise','quota_account','financial_budget','provider_account','access_key')),
	CONSTRAINT fk_enterprise_alert_events_acknowledged_by_user_id_users FOREIGN KEY(acknowledged_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_enterprise_alert_events_policy FOREIGN KEY(enterprise_id, policy_id) REFERENCES enterprise_alert_policies (enterprise_id, id),
	CONSTRAINT uq_enterprise_alert_events_fingerprint UNIQUE (enterprise_id, fingerprint),
	CONSTRAINT uq_enterprise_alert_events_owner UNIQUE (enterprise_id, id)
) COMMENT='企业告警事件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_alert_inbox_items (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	alert_event_id BIGINT NOT NULL COMMENT '告警事件ID',
	recipient_user_id INTEGER NOT NULL COMMENT '接收人用户ID',
	notification_kind VARCHAR(16) NOT NULL COMMENT '通知种类',
	title VARCHAR(255) NOT NULL COMMENT '标题',
	message TEXT NOT NULL COMMENT '消息内容',
	is_read BOOL NOT NULL COMMENT '是否读取' DEFAULT '0',
	read_at DATETIME(6) COMMENT '已读时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_enterprise_alert_inbox_items PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_alert_inbox_items_enterprise_alert_inbox_i_d45c CHECK (notification_kind IN ('opened','reminder','recovered')),
	CONSTRAINT fk_enterprise_alert_inbox_items_event FOREIGN KEY(enterprise_id, alert_event_id) REFERENCES enterprise_alert_events (enterprise_id, id) ON DELETE CASCADE,
	CONSTRAINT fk_enterprise_alert_inbox_items_user FOREIGN KEY(enterprise_id, recipient_user_id) REFERENCES users (enterprise_id, id),
	CONSTRAINT uq_enterprise_alert_inbox_items_event_user UNIQUE (alert_event_id, recipient_user_id, notification_kind)
) COMMENT='企业告警收件箱' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_alert_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	policy_code VARCHAR(96) NOT NULL COMMENT '策略编码',
	scenario_code VARCHAR(64) NOT NULL COMMENT '场景编码',
	template_version INTEGER NOT NULL COMMENT '模板版本' DEFAULT '1',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	severity VARCHAR(16) NOT NULL COMMENT '严重级别：info/warning/critical',
	settings JSON NOT NULL COMMENT '设置(JSON)',
	target_scope JSON NOT NULL COMMENT '目标范围(JSON)',
	cooldown_seconds INTEGER NOT NULL COMMENT '冷却秒数' DEFAULT '86400',
	notify_on_recovery BOOL NOT NULL COMMENT '恢复时是否通知' DEFAULT '1',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '0',
	last_evaluated_at DATETIME(6) COMMENT '最近evaluated时间',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	updated_by_user_id INTEGER NOT NULL COMMENT '更新人用户ID',
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_enterprise_alert_policies PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_alert_policies_enterprise_alert_policies_cooldown CHECK (cooldown_seconds >= 0),
	CONSTRAINT ck_enterprise_alert_policies_enterprise_alert_policies_severity CHECK (severity IN ('info','warning','critical')),
	CONSTRAINT ck_enterprise_alert_policies_enterprise_alert_policies_t_2427 CHECK (template_version > 0),
	CONSTRAINT fk_enterprise_alert_policies_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_enterprise_alert_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_enterprise_alert_policies_updated_by_user_id_users FOREIGN KEY(updated_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_enterprise_alert_policies_code UNIQUE (enterprise_id, policy_code),
	CONSTRAINT uq_enterprise_alert_policies_owner UNIQUE (enterprise_id, id)
) COMMENT='企业告警策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_alert_recipients (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	policy_id BIGINT NOT NULL COMMENT '策略ID',
	user_id INTEGER NOT NULL COMMENT '用户ID',
	channel_type VARCHAR(16) NOT NULL COMMENT '渠道类型',
	notification_channel_id BIGINT COMMENT '通知渠道ID',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '1',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_enterprise_alert_recipients PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_alert_recipients_enterprise_alert_recipien_f011 CHECK ((channel_type = 'in_app' AND notification_channel_id IS NULL) OR (channel_type = 'email' AND notification_channel_id IS NOT NULL)),
	CONSTRAINT ck_enterprise_alert_recipients_enterprise_alert_recipien_6ab6 CHECK (channel_type IN ('in_app','email')),
	CONSTRAINT fk_enterprise_alert_recipients_channel FOREIGN KEY(notification_channel_id, enterprise_id) REFERENCES notification_channels (id, enterprise_id),
	CONSTRAINT fk_enterprise_alert_recipients_policy FOREIGN KEY(enterprise_id, policy_id) REFERENCES enterprise_alert_policies (enterprise_id, id) ON DELETE CASCADE,
	CONSTRAINT fk_enterprise_alert_recipients_user FOREIGN KEY(enterprise_id, user_id) REFERENCES users (enterprise_id, id),
	CONSTRAINT uq_enterprise_alert_recipients_binding UNIQUE (policy_id, channel_type, user_id)
) COMMENT='企业告警接收人' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_brand_domains (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	host VARCHAR(255) NOT NULL COMMENT '主机',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	verification_token_hash VARCHAR(64) NOT NULL COMMENT '验证令牌哈希',
	verification_method VARCHAR(16) NOT NULL COMMENT '验证方法',
	verified_at DATETIME(6) COMMENT '验证时间',
	is_primary BOOL NOT NULL COMMENT '是否主项',
	created_by INTEGER NOT NULL COMMENT '创建人ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_enterprise_brand_domains PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_brand_domains_brand_domains_status CHECK (status IN ('pending','verified','disabled')),
	CONSTRAINT fk_enterprise_brand_domains_created_by_users FOREIGN KEY(created_by) REFERENCES users (id),
	CONSTRAINT fk_enterprise_brand_domains_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_enterprise_brand_domains_host UNIQUE (host)
) COMMENT='企业品牌域名' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprises (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	name VARCHAR(128) NOT NULL COMMENT '企业名称',
	code VARCHAR(64) NOT NULL COMMENT '企业编码，唯一',
	contact_name VARCHAR(64) COMMENT '联系人',
	contact_email VARCHAR(128) COMMENT '联系邮箱',
	contact_phone VARCHAR(32) COMMENT '联系电话',
	config JSON COMMENT '企业配置(JSON)，如审批工作流开关',
	base_currency VARCHAR(3) NOT NULL COMMENT '企业财务本位币' DEFAULT 'CNY',
	financial_timezone VARCHAR(64) NOT NULL COMMENT '财务期间时区' DEFAULT 'Asia/Shanghai',
	cost_rounding_scale SMALLINT NOT NULL COMMENT '成本账量化小数位' DEFAULT '6',
	cost_rounding_mode VARCHAR(32) NOT NULL COMMENT '成本账舍入模式' DEFAULT 'ROUND_HALF_UP',
	is_active BOOL NOT NULL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_enterprises PRIMARY KEY (id),
	CONSTRAINT ck_enterprises_enterprises_base_currency CHECK (CHAR_LENGTH(base_currency) = 3),
	CONSTRAINT ck_enterprises_enterprises_cost_rounding_mode CHECK (cost_rounding_mode = 'ROUND_HALF_UP'),
	CONSTRAINT ck_enterprises_enterprises_cost_rounding_scale CHECK (cost_rounding_scale BETWEEN 0 AND 12)
) COMMENT='企业' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE export_schedules (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	notification_channel_id BIGINT COMMENT '通知渠道ID',
	schedule_code VARCHAR(64) NOT NULL COMMENT '计划编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	filter_spec JSON NOT NULL COMMENT '过滤规格(JSON)',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	frequency VARCHAR(16) NOT NULL COMMENT '频率',
	schedule_spec JSON NOT NULL COMMENT '调度规格',
	timezone VARCHAR(64) NOT NULL COMMENT '时区',
	format VARCHAR(16) NOT NULL COMMENT '格式',
	next_run_at DATETIME(6) COMMENT '下次运行时间',
	last_run_at DATETIME(6) COMMENT '最近运行时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_export_schedules PRIMARY KEY (id),
	CONSTRAINT ck_export_schedules_export_schedules_active_next_run CHECK (status <> 'active' OR next_run_at IS NOT NULL),
	CONSTRAINT ck_export_schedules_export_schedules_format CHECK (format IN ('csv','xlsx','json')),
	CONSTRAINT ck_export_schedules_export_schedules_frequency CHECK (frequency IN ('hourly','daily','weekly','monthly')),
	CONSTRAINT ck_export_schedules_export_schedules_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT ck_export_schedules_export_schedules_status CHECK (status IN ('active','paused','disabled','error')),
	CONSTRAINT ck_export_schedules_export_schedules_timezone CHECK (CHAR_LENGTH(timezone) > 0),
	CONSTRAINT fk_export_schedules_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_export_schedules_notification_channel FOREIGN KEY(notification_channel_id, enterprise_id) REFERENCES notification_channels (id, enterprise_id),
	CONSTRAINT uq_export_schedules_enterprise_code UNIQUE (enterprise_id, schedule_code)
) COMMENT='导出计划任务' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE gateway_requests (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	client_idempotency_key VARCHAR(128) COMMENT '客户端幂等键',
	request_payload_hash VARCHAR(64) NOT NULL COMMENT '请求载荷哈希',
	accounting_kind VARCHAR(16) NOT NULL COMMENT '核算类型',
	user_id INTEGER NOT NULL COMMENT '用户ID',
	user_primary_department_id INTEGER NOT NULL COMMENT '用户主部门ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	accounting_scope VARCHAR(16) NOT NULL COMMENT '核算作用域',
	department_id INTEGER COMMENT '部门ID',
	project_id INTEGER COMMENT '项目ID',
	project_department_allocation_id BIGINT COMMENT '项目部门分配ID',
	scope_snapshot JSON NOT NULL COMMENT '作用域快照(JSON)',
	client_type VARCHAR(32) NOT NULL COMMENT '客户端类型',
	requested_model_raw VARCHAR(255) NOT NULL COMMENT '请求原始模型名',
	requested_collection_id BIGINT COMMENT '请求企业集合ID',
	collection_alias_id BIGINT COMMENT '企业集合调用别名ID',
	normalized_service_tier VARCHAR(32) COMMENT '归一化服务档位',
	estimate_snapshot JSON COMMENT '估算快照(JSON)',
	estimated_quota_eq DECIMAL(24, 12) COMMENT '估算配额等值',
	routing_policy_id BIGINT COMMENT '路由策略ID',
	routing_policy_version INTEGER COMMENT '路由策略版本',
	routing_candidate_snapshot JSON COMMENT '路由候选快照(JSON)',
	quota_account_id BIGINT COMMENT '额度账户ID',
	stream BOOL NOT NULL COMMENT '是否流式' DEFAULT '0',
	accumulated_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'accumulated额度等值' DEFAULT '0',
	billable_attempt_count INTEGER NOT NULL COMMENT 'billable尝试数量' DEFAULT '0',
	status VARCHAR(32) NOT NULL COMMENT '状态',
	failure_code VARCHAR(64) COMMENT '失败码',
	received_at DATETIME(6) NOT NULL COMMENT 'received时间',
	admitted_at DATETIME(6) COMMENT '准入时间',
	completed_at DATETIME(6) COMMENT '完成时间',
	accounted_at DATETIME(6) COMMENT '入账时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_gateway_requests PRIMARY KEY (id),
	CONSTRAINT ck_gateway_requests_gateway_requests_accounting_kind CHECK (accounting_kind = 'usage'),
	CONSTRAINT ck_gateway_requests_gateway_requests_accounting_scope CHECK (accounting_scope IN ('department','project')),
	CONSTRAINT ck_gateway_requests_gateway_requests_accumulated CHECK (accumulated_quota_eq >= 0),
	CONSTRAINT ck_gateway_requests_gateway_requests_admission_bundle CHECK (status = 'waiting_quota_cycle' OR (admitted_at IS NOT NULL AND requested_collection_id IS NOT NULL AND collection_alias_id IS NOT NULL AND normalized_service_tier IS NOT NULL AND estimate_snapshot IS NOT NULL AND quota_account_id IS NOT NULL AND routing_policy_id IS NOT NULL AND routing_policy_version IS NOT NULL AND routing_candidate_snapshot IS NOT NULL)),
	CONSTRAINT ck_gateway_requests_gateway_requests_admission_order CHECK (admitted_at IS NULL OR admitted_at >= received_at),
	CONSTRAINT ck_gateway_requests_gateway_requests_attempt_count CHECK (billable_attempt_count >= 0),
	CONSTRAINT ck_gateway_requests_gateway_requests_completion_order CHECK (completed_at IS NULL OR completed_at >= received_at),
	CONSTRAINT ck_gateway_requests_gateway_requests_estimate CHECK (estimated_quota_eq IS NULL OR estimated_quota_eq >= 0),
	CONSTRAINT ck_gateway_requests_gateway_requests_scope_subject CHECK ((accounting_scope = 'department' AND department_id IS NOT NULL AND project_id IS NULL AND project_department_allocation_id IS NULL) OR (accounting_scope = 'project' AND department_id IS NULL AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)),
	CONSTRAINT ck_gateway_requests_gateway_requests_status CHECK (status IN ('waiting_quota_cycle','admitted','reserved','upstream_running','accounting_pending','accounted','unknown_usage','released','failed')),
	CONSTRAINT fk_gateway_requests_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_gateway_requests_collection_alias_id_collection_aliases FOREIGN KEY(collection_alias_id) REFERENCES collection_aliases (id),
	CONSTRAINT fk_gateway_requests_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_gateway_requests_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_gateway_requests_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_gateway_requests_project_department FOREIGN KEY(enterprise_id, project_department_allocation_id) REFERENCES project_department_allocations (enterprise_id, id),
	CONSTRAINT fk_gateway_requests_quota_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_gateway_requests_requested_collection_id_model_collections FOREIGN KEY(requested_collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_gateway_requests_routing_policy_id_routing_policies FOREIGN KEY(routing_policy_id) REFERENCES routing_policies (id),
	CONSTRAINT fk_gateway_requests_user_id_users FOREIGN KEY(user_id) REFERENCES users (id),
	CONSTRAINT fk_gateway_requests_user_primary_department_id_departments FOREIGN KEY(user_primary_department_id) REFERENCES departments (id),
	CONSTRAINT uq_gateway_requests_client_idempotency UNIQUE (enterprise_id, access_key_id, client_type, client_idempotency_key),
	CONSTRAINT uq_gateway_requests_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_gateway_requests_enterprise_request UNIQUE (enterprise_id, request_id),
	CONSTRAINT uq_gateway_requests_request_id UNIQUE (request_id)
) COMMENT='网关请求主记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE ip_whitelist (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	name VARCHAR(128) NOT NULL COMMENT '规则名称',
	whitelist_type VARCHAR(32) NOT NULL COMMENT '白名单类型: proxy_api=代理API admin_login=管理后台登录',
	allowed_ips JSON NOT NULL COMMENT '允许的IP/网段列表，如["192.168.1.0/24","10.0.0.1"]',
	enterprise_id INTEGER COMMENT '所属企业ID，NULL表示系统级规则',
	description VARCHAR(256) COMMENT '描述',
	is_active BOOL NOT NULL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_ip_whitelist PRIMARY KEY (id),
	CONSTRAINT fk_ip_whitelist_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uk_type_enterprise UNIQUE (whitelist_type, enterprise_id, deleted_at)
) COMMENT='IP 白名单' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE licensing_installations (
	id INTEGER NOT NULL COMMENT '唯一部署行，固定为 1',
	deployment_id VARCHAR(32) NOT NULL COMMENT '初始化生成的部署标识',
	accepted_revision INTEGER NOT NULL COMMENT '已接受商业授权的最大修订号' DEFAULT '0',
	signed_document TEXT COMMENT '完整签名商业授权；不能信任未验签列',
	document_digest VARCHAR(64) COMMENT '受保护头、载荷和签名的 SHA256',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_licensing_installations PRIMARY KEY (id),
	CONSTRAINT ck_licensing_installations_licensing_installation_revision CHECK (accepted_revision >= 0),
	CONSTRAINT ck_licensing_installations_licensing_installation_singleton CHECK (id = 1),
	CONSTRAINT ck_licensing_installations_licensing_installation_version CHECK (version > 0),
	CONSTRAINT uq_licensing_installations_deployment UNIQUE (deployment_id)
) COMMENT='部署授权状态；签名文件验签后才能解释为有效权益' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE local_inference_model_syncs (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	target_type VARCHAR(16) NOT NULL COMMENT '目标类型',
	target_id BIGINT NOT NULL COMMENT '目标ID',
	requested_by_user_id INTEGER NOT NULL COMMENT 'requested由用户ID',
	idempotency_key VARCHAR(128) COMMENT '幂等键',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	claim_token VARCHAR(64) COMMENT 'claim令牌',
	claim_expires_at DATETIME(6) COMMENT '领取截止时间',
	started_at DATETIME(6) COMMENT '开始时间',
	finished_at DATETIME(6) COMMENT '结束时间',
	discovered_count INTEGER NOT NULL COMMENT 'discovered数量',
	created_count INTEGER NOT NULL COMMENT '创建数量',
	updated_count INTEGER NOT NULL COMMENT '更新数量',
	missing_count INTEGER NOT NULL COMMENT 'missing数量',
	failed_count INTEGER NOT NULL COMMENT '失败数量',
	unmapped_count INTEGER NOT NULL COMMENT '未映射数量',
	result_summary JSON COMMENT '结果摘要',
	error_code VARCHAR(64) COMMENT '错误码',
	safe_message VARCHAR(255) COMMENT '安全提示文案',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_local_inference_model_syncs PRIMARY KEY (id),
	CONSTRAINT ck_local_inference_model_syncs_ck_local_inference_model__0ede CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_local_inference_model_syncs_ck_local_inference_model__b735 CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_local_inference_model_syncs_ck_local_inference_model__710a CHECK (status IN ('queued','running','completed','partial','failed')),
	CONSTRAINT ck_local_inference_model_syncs_ck_local_inference_model__836d CHECK (target_type IN ('account','provider','pool')),
	CONSTRAINT ck_local_inference_model_syncs_local_model_sync_claim_pair CHECK ((claim_token IS NULL AND claim_expires_at IS NULL) OR (status = 'running' AND claim_token IS NOT NULL AND claim_expires_at IS NOT NULL)),
	CONSTRAINT fk_local_inference_model_syncs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_local_inference_model_syncs_requested_by_user_id_users FOREIGN KEY(requested_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_local_inference_model_syncs_idempotency UNIQUE (scope_key, idempotency_key)
) COMMENT='本地推理模型同步' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE local_inference_network_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	allowed_cidrs JSON NOT NULL COMMENT '允许的CIDR列表(JSON)',
	allowed_host_patterns JSON NOT NULL COMMENT '允许的主机模式(JSON)',
	allowed_dns_suffixes JSON NOT NULL COMMENT '允许的DNS后缀(JSON)',
	allowed_ports JSON NOT NULL COMMENT '允许的端口列表(JSON)',
	allowed_schemes JSON NOT NULL COMMENT '允许的协议方案(JSON)',
	allow_loopback BOOL NOT NULL COMMENT '是否允许回环地址' DEFAULT '0',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_local_inference_network_policies PRIMARY KEY (id),
	CONSTRAINT ck_local_inference_network_policies_ck_local_inference_n_d25c CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_local_inference_network_policies_ck_local_inference_n_aa23 CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_local_inference_network_policies_ck_local_inference_n_c05b CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_local_inference_network_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_local_inference_network_policies_name UNIQUE (scope_key, name),
	CONSTRAINT uq_local_inference_network_policies_scope UNIQUE (id, scope_key)
) COMMENT='本地推理网络策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE masking_rules (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	name VARCHAR(100) NOT NULL COMMENT '名称',
	rule_type VARCHAR(16) NOT NULL COMMENT '规则类型：regex/keyword/position',
	pattern TEXT NOT NULL COMMENT '匹配模式',
	replacement VARCHAR(200) COMMENT '替换内容',
	mask_mode VARCHAR(16) COMMENT '掩码模式：full/partial/replace',
	priority INTEGER COMMENT '优先级',
	is_active BOOL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_masking_rules PRIMARY KEY (id),
	CONSTRAINT fk_masking_rules_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uk_masking_enterprise_name UNIQUE (enterprise_id, name)
) COMMENT='脱敏规则' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE models_dev_import_receipts (
	id BIGINT NOT NULL COMMENT '回执 ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业',
	preview_token VARCHAR(64) NOT NULL COMMENT '绑定预览输入与目标版本的摘要',
	actor_user_id INTEGER NOT NULL COMMENT '导入操作人',
	payload JSON NOT NULL COMMENT '来源身份、映射、差异及幂等结果',
	created_at DATETIME(6) NOT NULL COMMENT '导入时间 UTC',
	CONSTRAINT pk_models_dev_import_receipts PRIMARY KEY (id),
	CONSTRAINT fk_models_dev_import_receipts_actor_user_id_users FOREIGN KEY(actor_user_id) REFERENCES users (id),
	CONSTRAINT fk_models_dev_import_receipts_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_models_dev_import_receipt UNIQUE (enterprise_id, preview_token)
) COMMENT='models.dev 手动导入审计与幂等回执' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE notification_channels (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	credential_id BIGINT COMMENT '凭证ID',
	channel_code VARCHAR(64) NOT NULL COMMENT '渠道编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	channel_type VARCHAR(16) NOT NULL COMMENT '渠道类型',
	public_config JSON NOT NULL COMMENT '公钥配置(JSON)',
	event_types JSON COMMENT '事件类型列表(JSON)',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	last_health_at DATETIME(6) COMMENT '最近健康度时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_notification_channels PRIMARY KEY (id),
	CONSTRAINT ck_notification_channels_notification_channels_active_credential CHECK ((channel_type = 'in_app' AND credential_id IS NULL) OR (channel_type <> 'in_app' AND (status <> 'active' OR credential_id IS NOT NULL))),
	CONSTRAINT ck_notification_channels_notification_channels_status CHECK (status IN ('active','disabled','unhealthy')),
	CONSTRAINT ck_notification_channels_notification_channels_type CHECK (channel_type IN ('smtp','webhook','im','in_app')),
	CONSTRAINT fk_notification_channels_credential_owner FOREIGN KEY(credential_id, enterprise_id) REFERENCES credentials (id, enterprise_id),
	CONSTRAINT fk_notification_channels_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_notification_channels_enterprise_code UNIQUE (enterprise_id, channel_code),
	CONSTRAINT uq_notification_channels_id_enterprise UNIQUE (id, enterprise_id)
) COMMENT='通知渠道' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE oa_configs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	credential_id BIGINT COMMENT '凭证ID',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	allowed_ips JSON COMMENT '允许的IP列表(JSON)',
	is_active BOOL NOT NULL COMMENT '是否启用' DEFAULT '0',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_oa_configs PRIMARY KEY (id),
	CONSTRAINT fk_oa_configs_credential_owner FOREIGN KEY(credential_id, enterprise_id) REFERENCES credentials (id, enterprise_id),
	CONSTRAINT fk_oa_configs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id) ON DELETE CASCADE,
	CONSTRAINT uq_oa_configs_enterprise UNIQUE (enterprise_id)
) COMMENT='OA 对接配置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE oa_offboard_logs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	email VARCHAR(128) COMMENT '目标用户邮箱',
	user_id INTEGER COMMENT '匹配到的用户ID',
	event_id VARCHAR(128) NOT NULL COMMENT 'OA 事件ID（幂等去重键）',
	employee_no VARCHAR(64) COMMENT '员工工号',
	dept_code VARCHAR(64) COMMENT '部门编码',
	reason VARCHAR(256) COMMENT '离职原因',
	status VARCHAR(32) NOT NULL COMMENT '处理状态：success=成功 user_not_found=未找到用户 already_disabled=已禁用 error=异常',
	released_quota DECIMAL(24, 12) COMMENT '释放的额度总数',
	keys_disabled INTEGER COMMENT '禁用的 API Key 数量',
	detail JSON COMMENT '处理详情',
	source_ip VARCHAR(64) COMMENT '请求来源 IP',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_oa_offboard_logs PRIMARY KEY (id),
	CONSTRAINT fk_oa_offboard_logs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id) ON DELETE CASCADE,
	CONSTRAINT fk_oa_offboard_logs_user_id_users FOREIGN KEY(user_id) REFERENCES users (id),
	CONSTRAINT uq_oa_offboard_enterprise_event UNIQUE (enterprise_id, event_id)
) COMMENT='OA 离职同步日志' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE operation_reason_codes (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scene VARCHAR(64) NOT NULL COMMENT 'scene',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name_zh_cn VARCHAR(128) NOT NULL COMMENT '名称zhcn',
	name_en VARCHAR(128) COMMENT '名称en',
	description VARCHAR(512) COMMENT '描述',
	note_policy VARCHAR(16) NOT NULL COMMENT '备注策略' DEFAULT 'optional',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'active',
	is_default BOOL NOT NULL COMMENT '是否默认' DEFAULT '0',
	sort_order INTEGER NOT NULL COMMENT '排序' DEFAULT '0',
	active_default_key VARCHAR(96) GENERATED ALWAYS AS (CASE WHEN status = 'active' AND is_default = 1 THEN CONCAT(enterprise_id, ':', scene) ELSE NULL END) STORED COMMENT '活跃默认键',
	created_by_user_id INTEGER COMMENT '创建人用户ID',
	updated_by_user_id INTEGER COMMENT '更新人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_operation_reason_codes PRIMARY KEY (id),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_code CHECK (code REGEXP '^[a-z][a-z0-9_]{1,63}$'),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_default_active CHECK (is_default = 0 OR status = 'active'),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_name_zh_cn CHECK (CHAR_LENGTH(TRIM(name_zh_cn)) > 0),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_note_policy CHECK (note_policy IN ('optional','required','forbidden')),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_scene CHECK (scene IN ('quota_allocation','quota_reclaim','quota_adjustment_credit','quota_adjustment_debit','quota_grant','project_quota_allocation','project_quota_adjustment_credit','project_quota_adjustment_debit','project_department_allocation','project_close')),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_sort_order CHECK (sort_order >= 0),
	CONSTRAINT ck_operation_reason_codes_operation_reason_codes_status CHECK (status IN ('active','inactive')),
	CONSTRAINT fk_operation_reason_codes_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_operation_reason_codes_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_operation_reason_codes_updated_by_user_id_users FOREIGN KEY(updated_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_operation_reason_codes_active_default UNIQUE (active_default_key),
	CONSTRAINT uq_operation_reason_codes_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_operation_reason_codes_enterprise_id_scene UNIQUE (enterprise_id, id, scene),
	CONSTRAINT uq_operation_reason_codes_enterprise_scene_code UNIQUE (enterprise_id, scene, code)
) COMMENT='operation_reason_codes' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE outbox_events (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	event_id VARCHAR(64) NOT NULL COMMENT '事件ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	aggregate_type VARCHAR(64) NOT NULL COMMENT '聚合根类型',
	aggregate_id VARCHAR(128) NOT NULL COMMENT '聚合根ID',
	aggregate_version INTEGER COMMENT '聚合版本',
	event_type VARCHAR(128) NOT NULL COMMENT '事件类型',
	payload_version INTEGER NOT NULL COMMENT '载荷版本' DEFAULT '1',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	payload JSON NOT NULL COMMENT '载荷(JSON)',
	occurred_at DATETIME(6) NOT NULL COMMENT '业务发生时间',
	available_at DATETIME(6) NOT NULL COMMENT '可用时间',
	published_at DATETIME(6) COMMENT '发布时间',
	publish_attempts INTEGER NOT NULL COMMENT '发布尝试次数' DEFAULT '0',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_outbox_events PRIMARY KEY (id),
	CONSTRAINT ck_outbox_events_outbox_events_payload_version CHECK (payload_version > 0),
	CONSTRAINT ck_outbox_events_outbox_events_publication_order CHECK (published_at IS NULL OR published_at >= occurred_at),
	CONSTRAINT ck_outbox_events_outbox_events_publish_attempts CHECK (publish_attempts >= 0),
	CONSTRAINT fk_outbox_events_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_outbox_events_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_outbox_events_event UNIQUE (event_id)
) COMMENT='事务发件箱事件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE project_department_allocations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	department_id INTEGER NOT NULL COMMENT '部门ID',
	allocation_version INTEGER NOT NULL COMMENT '分配版本',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	valid_from DATETIME(6) NOT NULL COMMENT '有效起',
	valid_until DATETIME(6) COMMENT '有效截止',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_project_department_allocations PRIMARY KEY (id),
	CONSTRAINT ck_project_department_allocations_project_department_all_c306 CHECK (valid_until IS NULL OR valid_until > valid_from),
	CONSTRAINT ck_project_department_allocations_project_department_all_ab86 CHECK (status IN ('initializing','active','frozen','reclaimed','closed')),
	CONSTRAINT ck_project_department_allocations_project_department_all_ff9a CHECK (allocation_version > 0),
	CONSTRAINT fk_project_department_allocations_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_project_department_allocations_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT uq_project_department_allocations_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_project_department_allocations_version UNIQUE (enterprise_id, project_id, department_id, allocation_version)
) COMMENT='项目-部门额度分配' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE project_department_daily (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	project_id INTEGER NOT NULL COMMENT '项目ID',
	department_id INTEGER NOT NULL COMMENT '部门ID',
	bucket_date DATE NOT NULL COMMENT '日期桶',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	total_tokens BIGINT NOT NULL COMMENT '总Token数' DEFAULT '0',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额' DEFAULT '0',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	base_currency VARCHAR(3) COMMENT '本位币（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_project_department_daily PRIMARY KEY (id),
	CONSTRAINT ck_project_department_daily_project_department_daily_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_project_department_daily_project_department_daily_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 AND quota_eq_amount >= 0),
	CONSTRAINT ck_project_department_daily_project_department_daily_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_project_department_daily_project_department_daily_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT fk_project_department_daily_department_id_departments FOREIGN KEY(department_id) REFERENCES departments (id),
	CONSTRAINT fk_project_department_daily_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_project_department_daily_project_id_projects FOREIGN KEY(project_id) REFERENCES projects (id),
	CONSTRAINT uq_project_department_daily_matrix UNIQUE (enterprise_id, project_id, department_id, bucket_date, dimension_hash)
) COMMENT='项目部门日统计' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE project_quota_closure_lines (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	closure_id BIGINT NOT NULL COMMENT '关账ID',
	source_quota_account_id BIGINT NOT NULL COMMENT '来源额度账户ID',
	target_quota_account_id BIGINT NOT NULL COMMENT '目标额度账户ID',
	source_available_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '来源可用额度等值',
	returned_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'returned额度等值',
	settled_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'settled额度等值',
	reserved_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '预留配额等值',
	reclaim_transaction_id BIGINT NOT NULL COMMENT 'reclaim事务ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_project_quota_closure_lines PRIMARY KEY (id),
	CONSTRAINT ck_project_quota_closure_lines_project_quota_closure_lin_7f58 CHECK (source_available_quota_eq >= 0 AND returned_quota_eq >= 0 AND settled_quota_eq >= 0 AND reserved_quota_eq >= 0),
	CONSTRAINT fk_project_quota_closure_lines_closure FOREIGN KEY(enterprise_id, closure_id) REFERENCES project_quota_closures (enterprise_id, id),
	CONSTRAINT fk_project_quota_closure_lines_reclaim FOREIGN KEY(enterprise_id, reclaim_transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_project_quota_closure_lines_source FOREIGN KEY(enterprise_id, source_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_project_quota_closure_lines_target FOREIGN KEY(enterprise_id, target_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT uq_project_quota_closure_lines_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_project_quota_closure_lines_source UNIQUE (closure_id, source_quota_account_id)
) COMMENT='项目额度关账明细行' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE project_quota_closures (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	project_id INTEGER NOT NULL COMMENT '项目ID',
	project_quota_account_id BIGINT NOT NULL COMMENT '项目额度账户ID',
	target_parent_quota_account_id BIGINT NOT NULL COMMENT '目标父级额度账户ID',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	operator_user_id INTEGER NOT NULL COMMENT '操作人用户ID',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	operation_reason_id BIGINT NOT NULL COMMENT '运维原因ID',
	operation_reason_scene VARCHAR(64) NOT NULL COMMENT '运维原因scene',
	note VARCHAR(512) COMMENT '备注',
	started_at DATETIME(6) COMMENT '开始时间',
	completed_at DATETIME(6) COMMENT '完成时间',
	failure_reason VARCHAR(1024) COMMENT '失败原因',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_project_quota_closures PRIMARY KEY (id),
	CONSTRAINT ck_project_quota_closures_project_quota_closures_status CHECK (status IN ('pending','draining','processing','completed','failed')),
	CONSTRAINT ck_project_quota_closures_reason_scene CHECK (operation_reason_scene = 'project_close'),
	CONSTRAINT fk_project_quota_closures_operation_reason FOREIGN KEY(enterprise_id, operation_reason_id, operation_reason_scene) REFERENCES operation_reason_codes (enterprise_id, id, scene),
	CONSTRAINT fk_project_quota_closures_operator_user_id_users FOREIGN KEY(operator_user_id) REFERENCES users (id),
	CONSTRAINT fk_project_quota_closures_parent_account FOREIGN KEY(enterprise_id, target_parent_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_project_quota_closures_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_project_quota_closures_project_account FOREIGN KEY(enterprise_id, project_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT uq_project_quota_closures_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_project_quota_closures_idempotency UNIQUE (enterprise_id, idempotency_key),
	CONSTRAINT uq_project_quota_closures_project UNIQUE (enterprise_id, project_id)
) COMMENT='项目额度关账' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE projects (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	project_manager_id INTEGER NOT NULL COMMENT '项目managerID',
	predecessor_project_id INTEGER COMMENT 'predecessor项目ID',
	lifecycle VARCHAR(24) NOT NULL COMMENT '生命周期',
	start_at DATETIME(6) COMMENT '开始时间',
	end_at DATETIME(6) COMMENT '结束时间',
	description VARCHAR(1024) COMMENT '描述',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_projects PRIMARY KEY (id),
	CONSTRAINT ck_projects_projects_lifecycle CHECK (lifecycle IN ('planned','active','closing','completed','cancelled','archived')),
	CONSTRAINT ck_projects_projects_lifecycle_interval CHECK (end_at IS NULL OR start_at IS NULL OR end_at > start_at),
	CONSTRAINT fk_projects_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_projects_predecessor FOREIGN KEY(enterprise_id, predecessor_project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_projects_project_manager_id_users FOREIGN KEY(project_manager_id) REFERENCES users (id),
	CONSTRAINT uq_projects_enterprise_code UNIQUE (enterprise_id, code),
	CONSTRAINT uq_projects_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_projects_predecessor UNIQUE (enterprise_id, predecessor_project_id)
) COMMENT='项目' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_account_models (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	endpoint_identity VARCHAR(64) NOT NULL COMMENT 'endpoint身份',
	discovery_evidence JSON COMMENT 'discovery_evidence',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	provider_model_id INTEGER NOT NULL COMMENT '供应商模型ID',
	remote_model_id VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL COMMENT 'remote模型ID',
	is_active BOOL NOT NULL COMMENT '是否启用',
	is_manually_disabled BOOL NOT NULL COMMENT '是否manually停用',
	discovery_status VARCHAR(24) NOT NULL COMMENT '发现状态',
	capabilities JSON COMMENT '能力声明(JSON)',
	remote_metadata JSON COMMENT 'remote元数据(JSON)',
	discovered_at DATETIME(6) COMMENT '发现时间',
	last_seen_at DATETIME(6) COMMENT '最近seen时间',
	missing_since DATETIME(6) COMMENT '缺失起始时间',
	consecutive_missing INTEGER NOT NULL COMMENT '连续缺失次数',
	CONSTRAINT pk_provider_account_models PRIMARY KEY (id),
	CONSTRAINT fk_account_model_account_enterprise FOREIGN KEY(provider_account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_account_model_account_provider FOREIGN KEY(provider_account_id, provider_id) REFERENCES provider_accounts (id, provider_id),
	CONSTRAINT fk_account_model_catalog_provider FOREIGN KEY(provider_model_id, provider_id) REFERENCES provider_models (id, provider_id),
	CONSTRAINT fk_provider_account_models_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_account_models_provider_account_id_provider_accounts FOREIGN KEY(provider_account_id) REFERENCES provider_accounts (id),
	CONSTRAINT fk_provider_account_models_provider_model_id_provider_models FOREIGN KEY(provider_model_id) REFERENCES provider_models (id),
	CONSTRAINT uk_account_provider_model UNIQUE (provider_account_id, provider_model_id),
	CONSTRAINT uk_account_remote_model UNIQUE (provider_account_id, remote_model_id),
	CONSTRAINT uq_account_models_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='供应商账户可用模型' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_accounts (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	account_label VARCHAR(128) NOT NULL COMMENT '账户标签',
	base_url VARCHAR(512) COMMENT '基础URL',
	availability_mode VARCHAR(32) NOT NULL COMMENT '可用性模式',
	subscription_product_id BIGINT COMMENT '订阅产品ID',
	purchase_tier VARCHAR(64) COMMENT '采购档位',
	auth_scheme VARCHAR(32) NOT NULL COMMENT '认证方案',
	credential_generation INTEGER NOT NULL COMMENT '凭证generation',
	credential_id BIGINT COMMENT '凭证ID',
	quota_source_id BIGINT COMMENT '额度来源ID',
	quota_source_scope_key VARCHAR(128) COMMENT '额度来源作用域键',
	network_policy_id BIGINT COMMENT '网络策略ID',
	manual_status VARCHAR(24) NOT NULL COMMENT '手工状态',
	max_concurrency INTEGER NOT NULL COMMENT '最大并发',
	priority INTEGER NOT NULL COMMENT '优先级',
	weight NUMERIC(12, 6) NOT NULL COMMENT '权重',
	evidence_mode VARCHAR(32) NOT NULL COMMENT '证据模式',
	governance_mode VARCHAR(16) NOT NULL COMMENT 'governance模式' DEFAULT 'payg',
	capacity_estimation_config JSON COMMENT '订阅容量估算开关及原生额度资源选择',
	governance_exemption_reason VARCHAR(512) COMMENT 'governance豁免原因',
	governance_exemption_approved_by_user_id INTEGER COMMENT 'governance豁免审批由用户ID',
	governance_exemption_approved_at DATETIME(6) COMMENT 'governance豁免审批时间',
	system_zero_cost_approved_by_user_id INTEGER COMMENT '系统zero成本审批由用户ID',
	system_zero_cost_approved_at DATETIME(6) COMMENT '系统zero成本审批时间',
	system_zero_cost_reason VARCHAR(512) COMMENT '系统zero成本原因',
	system_zero_cost_purpose VARCHAR(512) COMMENT '系统zero成本purpose',
	unknown_usage_sla_seconds INTEGER NOT NULL COMMENT '未知用量SLA秒' DEFAULT '86400',
	unknown_usage_policy_version VARCHAR(32) NOT NULL COMMENT '未知用量策略版本',
	last_probe_status VARCHAR(32) NOT NULL COMMENT '最近探测状态' DEFAULT 'unknown',
	last_probe_at DATETIME(6) COMMENT '最近探测时间',
	last_probe_latency_ms INTEGER COMMENT '最近探测延迟毫秒',
	last_probe_code VARCHAR(64) COMMENT '最近探测编码',
	last_probe_message VARCHAR(255) COMMENT '最近探测消息',
	probe_claim_token VARCHAR(64) COMMENT '探测claim令牌',
	probe_claim_expires_at DATETIME(6) COMMENT '探测claim过期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_accounts PRIMARY KEY (id),
	CONSTRAINT ck_provider_accounts_provider_accounts_auth_credential CHECK ((auth_scheme = 'none' AND credential_id IS NULL) OR (auth_scheme = 'api_key' AND credential_id IS NOT NULL)),
	CONSTRAINT ck_provider_accounts_provider_accounts_auth_scheme CHECK (auth_scheme IN ('api_key','none')),
	CONSTRAINT ck_provider_accounts_provider_accounts_availability_mode CHECK (availability_mode IN ('quota_windows','prepaid_balance','unlimited')),
	CONSTRAINT ck_provider_accounts_provider_accounts_concurrency CHECK (max_concurrency > 0),
	CONSTRAINT ck_provider_accounts_provider_accounts_governance_exemption CHECK ((governance_mode = 'exempt' AND governance_exemption_reason IS NOT NULL AND governance_exemption_approved_by_user_id IS NOT NULL AND governance_exemption_approved_at IS NOT NULL) OR (governance_mode = 'payg' AND governance_exemption_reason IS NULL AND governance_exemption_approved_by_user_id IS NULL AND governance_exemption_approved_at IS NULL)),
	CONSTRAINT ck_provider_accounts_provider_accounts_governance_mode CHECK (governance_mode IN ('payg','exempt')),
	CONSTRAINT ck_provider_accounts_provider_accounts_last_probe_status CHECK (last_probe_status IN ('unknown','healthy','degraded','unavailable','unauthorized','protocol_mismatch')),
	CONSTRAINT ck_provider_accounts_provider_accounts_manual_status CHECK (manual_status IN ('enabled','disabled','reauth_required','credential_unreadable')),
	CONSTRAINT ck_provider_accounts_provider_accounts_priority CHECK (priority >= 0),
	CONSTRAINT ck_provider_accounts_provider_accounts_probe_claim_pair CHECK ((probe_claim_token IS NULL AND probe_claim_expires_at IS NULL) OR (probe_claim_token IS NOT NULL AND probe_claim_expires_at IS NOT NULL)),
	CONSTRAINT ck_provider_accounts_provider_accounts_quota_source_reference CHECK ((quota_source_id IS NULL AND quota_source_scope_key IS NULL) OR (quota_source_id IS NOT NULL AND quota_source_scope_key IS NOT NULL)),
	CONSTRAINT ck_provider_accounts_provider_accounts_scope CHECK (scope = 'enterprise'),
	CONSTRAINT ck_provider_accounts_provider_accounts_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_provider_accounts_provider_accounts_system_zero_cost CHECK ((scope = 'system' AND system_zero_cost_approved_by_user_id IS NOT NULL AND system_zero_cost_approved_at IS NOT NULL AND system_zero_cost_reason IS NOT NULL AND system_zero_cost_purpose IS NOT NULL) OR (scope = 'enterprise' AND system_zero_cost_approved_by_user_id IS NULL AND system_zero_cost_approved_at IS NULL AND system_zero_cost_reason IS NULL AND system_zero_cost_purpose IS NULL)),
	CONSTRAINT ck_provider_accounts_provider_accounts_unknown_sla CHECK (unknown_usage_sla_seconds > 0),
	CONSTRAINT ck_provider_accounts_provider_accounts_unlimited_has_no__1f62 CHECK (availability_mode <> 'unlimited' OR quota_source_id IS NULL),
	CONSTRAINT ck_provider_accounts_provider_accounts_weight CHECK (weight > 0),
	CONSTRAINT fk_provider_accounts_credential_scope FOREIGN KEY(credential_id, scope_key) REFERENCES provider_credentials (id, scope_key),
	CONSTRAINT fk_provider_accounts_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_accounts_governance_exemption_approved_by_us_2925 FOREIGN KEY(governance_exemption_approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_accounts_local_network_policy_scope FOREIGN KEY(network_policy_id, scope_key) REFERENCES local_inference_network_policies (id, scope_key),
	CONSTRAINT fk_provider_accounts_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT fk_provider_accounts_quota_source_scope FOREIGN KEY(quota_source_id, quota_source_scope_key) REFERENCES provider_quota_sources (id, scope_key),
	CONSTRAINT fk_provider_accounts_subscription_product FOREIGN KEY(subscription_product_id, provider_id, scope_key) REFERENCES provider_subscription_products (id, provider_id, scope_key),
	CONSTRAINT fk_provider_accounts_system_zero_cost_approved_by_user_id_users FOREIGN KEY(system_zero_cost_approved_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_provider_accounts_id_enterprise UNIQUE (id, enterprise_id),
	CONSTRAINT uq_provider_accounts_id_provider UNIQUE (id, provider_id),
	CONSTRAINT uq_provider_accounts_id_provider_scope UNIQUE (id, provider_id, scope_key),
	CONSTRAINT uq_provider_accounts_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_provider_accounts_scope_label UNIQUE (scope_key, provider_id, account_label)
) COMMENT='供应商账户' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_api_key_credentials (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	credential_id BIGINT NOT NULL COMMENT '凭证ID',
	secret_envelope_id BIGINT NOT NULL COMMENT '机密信封ID',
	placement VARCHAR(16) NOT NULL COMMENT '展示位置',
	parameter_name VARCHAR(128) NOT NULL COMMENT '参数名',
	value_prefix VARCHAR(32) COMMENT '值前缀',
	fingerprint_hint VARCHAR(32) COMMENT '指纹提示',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_api_key_credentials PRIMARY KEY (id),
	CONSTRAINT ck_provider_api_key_credentials_provider_api_key_credent_b1ba CHECK (placement IN ('header','query')),
	CONSTRAINT ck_provider_api_key_credentials_provider_api_key_credent_4d53 CHECK ((scope_key = 'system' AND enterprise_id IS NULL) OR (enterprise_id IS NOT NULL AND scope_key = CONCAT('enterprise:', enterprise_id))),
	CONSTRAINT fk_provider_api_key_credentials_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_api_key_credentials_envelope_owner FOREIGN KEY(secret_envelope_id, scope_key) REFERENCES credential_secret_envelopes (id, scope_key),
	CONSTRAINT fk_provider_api_key_credentials_owner FOREIGN KEY(credential_id, scope_key) REFERENCES provider_credentials (id, scope_key) ON DELETE CASCADE,
	CONSTRAINT uq_provider_api_key_credentials_credential UNIQUE (credential_id),
	CONSTRAINT uq_provider_api_key_credentials_envelope UNIQUE (secret_envelope_id)
) COMMENT='供应商 API Key 凭证' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_attempts (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	attempt_no INTEGER NOT NULL COMMENT '尝试序号',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	account_scope_key VARCHAR(128) NOT NULL COMMENT '账户作用域键',
	provider_model_id INTEGER NOT NULL COMMENT '供应商模型ID',
	target_pool_id BIGINT NOT NULL COMMENT '目标池ID',
	route_target_id VARCHAR(64) NOT NULL COMMENT 'route目标ID',
	collection_version INTEGER NOT NULL COMMENT 'collection版本',
	account_model_binding_id INTEGER NOT NULL COMMENT '账户模型绑定ID',
	collection_source_id BIGINT NOT NULL COMMENT 'collection来源ID',
	remote_model_id VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL COMMENT 'remote模型ID',
	served_collection_id BIGINT NOT NULL COMMENT '实际企业集合ID',
	valuation_model_id BIGINT NOT NULL COMMENT '估值模型ID',
	quota_reservation_id BIGINT COMMENT '额度预留ID',
	quota_eq_pricing_rule_id BIGINT COMMENT '额度等值pricing规则ID',
	pricing_rule_checksum VARCHAR(64) COMMENT 'pricing规则校验和',
	pricing_snapshot JSON COMMENT 'pricing快照(JSON)',
	estimated_quota_eq DECIMAL(24, 12) COMMENT '估算配额等值',
	upstream_request_id VARCHAR(255) COMMENT '上游请求ID',
	upstream_response_id VARCHAR(255) COLLATE utf8mb4_bin COMMENT '上游Responses响应ID（非HTTP请求ID）',
	upstream_reported_model VARCHAR(255) COMMENT '上游回报模型',
	status VARCHAR(32) NOT NULL COMMENT '状态',
	status_code INTEGER COMMENT '状态编码',
	latency_ms BIGINT COMMENT '延迟毫秒',
	first_byte_received BOOL NOT NULL COMMENT '首个字节received' DEFAULT '0',
	raw_input_tokens BIGINT COMMENT '原始输入Token数',
	raw_output_tokens BIGINT COMMENT '原始输出Token数',
	raw_cache_read_tokens BIGINT COMMENT '原始缓存读取Token数',
	raw_cache_creation_tokens BIGINT COMMENT '原始缓存创建Token数',
	raw_reasoning_tokens BIGINT COMMENT '原始推理Token数',
	usage_quality VARCHAR(16) COMMENT '用量质量',
	raw_usage_snapshot JSON COMMENT '原始用量快照(JSON)',
	raw_usage_hash VARCHAR(64) COMMENT '原始用量哈希',
	usage_normalization_version VARCHAR(32) COMMENT '用量归一化版本',
	cost_version_id_at_dispatch BIGINT COMMENT '成本版本ID时间dispatch',
	cost_resolution_status VARCHAR(24) NOT NULL COMMENT '成本resolution状态',
	may_have_consumed BOOL NOT NULL COMMENT '可能已消耗' DEFAULT '0',
	reconciliation_required BOOL NOT NULL COMMENT '是否需要对账' DEFAULT '0',
	upstream_idempotency_key VARCHAR(128) COMMENT '上游幂等键',
	outbound_payload_hash VARCHAR(64) NOT NULL COMMENT 'outbound载荷哈希',
	error_code VARCHAR(64) COMMENT '错误码',
	error_summary VARCHAR(1024) COMMENT '错误摘要',
	prepared_at DATETIME(6) NOT NULL COMMENT 'prepared时间',
	dispatch_started_at DATETIME(6) COMMENT 'dispatch开始时间',
	first_byte_at DATETIME(6) COMMENT '首个字节时间',
	unknown_usage_deadline_at DATETIME(6) COMMENT '未知用量截止时间',
	heartbeat_at DATETIME(6) COMMENT '心跳时间',
	terminal_at DATETIME(6) COMMENT 'terminal时间',
	settlement_status VARCHAR(20) COMMENT '结算状态',
	settlement_attempts INTEGER NOT NULL COMMENT '结算次数' DEFAULT '0',
	settlement_next_attempt_at DATETIME(6) COMMENT '结算下次尝试时间',
	settlement_lease_until DATETIME(6) COMMENT '结算租约截止',
	settlement_last_error VARCHAR(255) COMMENT '结算最近错误',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_attempts PRIMARY KEY (id),
	CONSTRAINT ck_provider_attempts_provider_attempts_attempt_no CHECK (attempt_no > 0),
	CONSTRAINT ck_provider_attempts_provider_attempts_cost_resolution CHECK (cost_resolution_status IN ('pending','resolved','missing','not_applicable')),
	CONSTRAINT ck_provider_attempts_provider_attempts_dispatch_order CHECK (dispatch_started_at IS NULL OR dispatch_started_at >= prepared_at),
	CONSTRAINT ck_provider_attempts_provider_attempts_pricing_bundle CHECK ((quota_reservation_id IS NULL AND quota_eq_pricing_rule_id IS NULL AND pricing_rule_checksum IS NULL AND (pricing_snapshot IS NULL OR JSON_TYPE(pricing_snapshot) IN ('NULL','null')) AND estimated_quota_eq IS NULL) OR (quota_reservation_id IS NOT NULL AND quota_eq_pricing_rule_id IS NOT NULL AND pricing_rule_checksum IS NOT NULL AND pricing_snapshot IS NOT NULL AND JSON_TYPE(pricing_snapshot) NOT IN ('NULL','null') AND estimated_quota_eq >= 0)),
	CONSTRAINT ck_provider_attempts_provider_attempts_status CHECK (status IN ('prepared','dispatching','succeeded','failed_pre_first_byte','failed_post_first_byte','partial','unknown_usage','cancelled')),
	CONSTRAINT ck_provider_attempts_provider_attempts_terminal_order CHECK (terminal_at IS NULL OR terminal_at >= prepared_at),
	CONSTRAINT ck_provider_attempts_provider_attempts_unknown_deadline CHECK (unknown_usage_deadline_at IS NULL OR may_have_consumed = 1),
	CONSTRAINT ck_provider_attempts_provider_attempts_usage_quality CHECK (usage_quality IS NULL OR usage_quality IN ('exact','estimated','pending','unknown')),
	CONSTRAINT fk_provider_attempts_account_model_binding_id_provider_a_bc89 FOREIGN KEY(account_model_binding_id) REFERENCES provider_account_models (id),
	CONSTRAINT fk_provider_attempts_account_scope FOREIGN KEY(account_id, account_scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT fk_provider_attempts_collection_source_id_model_collecti_024b FOREIGN KEY(collection_source_id) REFERENCES model_collection_sources (id),
	CONSTRAINT fk_provider_attempts_cost_version_id_at_dispatch_provide_16b2 FOREIGN KEY(cost_version_id_at_dispatch) REFERENCES provider_account_cost_versions (id),
	CONSTRAINT fk_provider_attempts_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_attempts_pricing_rule FOREIGN KEY(enterprise_id, quota_eq_pricing_rule_id) REFERENCES quota_eq_pricing_rule_versions (enterprise_id, id),
	CONSTRAINT fk_provider_attempts_provider_model_id_provider_models FOREIGN KEY(provider_model_id) REFERENCES provider_models (id),
	CONSTRAINT fk_provider_attempts_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT fk_provider_attempts_quota_reservation FOREIGN KEY(enterprise_id, quota_reservation_id) REFERENCES quota_reservations (enterprise_id, id),
	CONSTRAINT fk_provider_attempts_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT fk_provider_attempts_served_collection_id_model_collections FOREIGN KEY(served_collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_provider_attempts_target_pool_id_account_pools FOREIGN KEY(target_pool_id) REFERENCES account_pools (id),
	CONSTRAINT fk_provider_attempts_valuation_model_id_model_collections FOREIGN KEY(valuation_model_id) REFERENCES model_collections (id),
	CONSTRAINT uq_provider_attempts_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_provider_attempts_request_no UNIQUE (enterprise_id, request_id, attempt_no)
) COMMENT='供应商调用尝试' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_configuration_drafts (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	payload JSON NOT NULL COMMENT '配置载荷或执行结果',
	preview JSON COMMENT '变更预览与影响范围',
	state_digest VARCHAR(64) COMMENT '预览状态摘要',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_configuration_drafts PRIMARY KEY (id),
	CONSTRAINT ck_provider_configuration_drafts_ck_provider_configurati_e55b CHECK (provider_scope_key = CONCAT('enterprise:', enterprise_id)),
	CONSTRAINT ck_provider_configuration_drafts_ck_provider_configurati_3b7f CHECK (status IN ('draft', 'partial', 'completed')),
	CONSTRAINT fk_provider_configuration_drafts_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_configuration_drafts_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_configuration_drafts_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT uq_provider_configuration_drafts_owner UNIQUE (id, enterprise_id)
) COMMENT='供应商一体配置草稿' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_configuration_operations (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	draft_id VARCHAR(36) NOT NULL COMMENT '草稿ID',
	draft_version INTEGER NOT NULL COMMENT '草稿版本',
	applied_by_user_id INTEGER NOT NULL COMMENT '执行人用户ID',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	result JSON NOT NULL COMMENT '配置载荷或执行结果',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_provider_configuration_operations PRIMARY KEY (id),
	CONSTRAINT ck_provider_configuration_operations_ck_provider_configu_c387 CHECK (draft_version > 0),
	CONSTRAINT ck_provider_configuration_operations_ck_provider_configu_79f6 CHECK (status IN ('partial', 'completed')),
	CONSTRAINT fk_provider_configuration_operations_applied_by_user_id_users FOREIGN KEY(applied_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_configuration_operations_draft_owner FOREIGN KEY(draft_id, enterprise_id) REFERENCES provider_configuration_drafts (id, enterprise_id),
	CONSTRAINT fk_provider_configuration_operations_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id)
) COMMENT='供应商配置执行回执' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_credentials (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	credential_id BIGINT NOT NULL COMMENT '凭证ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	credential_type VARCHAR(16) NOT NULL COMMENT '凭证类型',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_credentials PRIMARY KEY (id),
	CONSTRAINT ck_provider_credentials_provider_credentials_scope_enterprise CHECK ((scope_key = 'system' AND enterprise_id IS NULL) OR (enterprise_id IS NOT NULL AND scope_key = CONCAT('enterprise:', enterprise_id))),
	CONSTRAINT ck_provider_credentials_provider_credentials_type CHECK (credential_type = 'api_key'),
	CONSTRAINT fk_provider_credentials_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_credentials_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT fk_provider_credentials_root_owner FOREIGN KEY(credential_id, scope_key) REFERENCES credentials (id, scope_key) ON DELETE CASCADE,
	CONSTRAINT uq_provider_credentials_credential UNIQUE (credential_id),
	CONSTRAINT uq_provider_credentials_id_enterprise UNIQUE (id, enterprise_id),
	CONSTRAINT uq_provider_credentials_id_scope UNIQUE (id, scope_key)
) COMMENT='供应商凭证绑定' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_error_mappings (
	id INTEGER NOT NULL COMMENT '错误映射规则 ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业 ID',
	provider_id INTEGER NOT NULL COMMENT '实际派发供应商 ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商企业范围键',
	name VARCHAR(128) NOT NULL COMMENT '规则名称',
	match_type VARCHAR(16) NOT NULL COMMENT 'message 匹配方式：exact/regex',
	pattern TEXT NOT NULL COMMENT '完全匹配文案或 RE2 正则',
	replacement TEXT NOT NULL COMMENT '命中后整个 message 的替换文案',
	priority INTEGER NOT NULL COMMENT '匹配优先级，数值大者先匹配' DEFAULT '0',
	enabled BOOL NOT NULL COMMENT '是否启用规则' DEFAULT '1',
	deleted_at DATETIME(6) COMMENT '逻辑删除时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_provider_error_mappings PRIMARY KEY (id),
	CONSTRAINT ck_provider_error_mappings_provider_error_mapping_match_type CHECK (match_type IN ('exact','regex')),
	CONSTRAINT ck_provider_error_mappings_provider_error_mapping_priority CHECK (priority BETWEEN 0 AND 1000),
	CONSTRAINT ck_provider_error_mappings_provider_error_mapping_scope CHECK (provider_scope_key = CONCAT('enterprise:', enterprise_id)),
	CONSTRAINT fk_provider_error_mappings_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_error_mappings_provider FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key)
) COMMENT='企业供应商错误 message 映射规则' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_models (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	model_name VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL COMMENT '模型名称',
	display_name VARCHAR(128) COMMENT '显示名称',
	is_active BOOL NOT NULL COMMENT '是否启用',
	availability_status VARCHAR(32) NOT NULL COMMENT '可用性状态',
	model_metadata JSON COMMENT '模型元数据(JSON)',
	last_synced_at DATETIME(6) COMMENT '最近synced时间',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_provider_models PRIMARY KEY (id),
	CONSTRAINT fk_provider_models_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uk_provider_model_name UNIQUE (provider_id, model_name),
	CONSTRAINT uq_provider_models_id_provider UNIQUE (id, provider_id)
) COMMENT='供应商模型目录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_quota_sources (
	is_default BOOL NOT NULL COMMENT '企业供应商默认查询配置' DEFAULT '0',
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	preset_code VARCHAR(64) COMMENT '预设编码',
	resource_mode VARCHAR(32) NOT NULL COMMENT '资源模式',
	acquisition_mode VARCHAR(32) NOT NULL COMMENT '获取模式',
	auth_scheme VARCHAR(32) NOT NULL COMMENT '认证方案',
	request_config JSON NOT NULL COMMENT '请求配置(JSON)',
	response_mapping JSON NOT NULL COMMENT '响应映射(JSON)',
	host_allowlist JSON NOT NULL COMMENT '主机白名单(JSON)',
	timeout_ms INTEGER NOT NULL COMMENT '超时毫秒',
	max_response_bytes INTEGER NOT NULL COMMENT '最大响应字节',
	poll_enabled BOOL NOT NULL COMMENT '轮询启用' DEFAULT '1',
	poll_interval_seconds INTEGER NOT NULL COMMENT '轮询interval秒',
	freshness_grace_seconds INTEGER NOT NULL COMMENT 'freshnessgrace秒',
	failure_retry_min_seconds INTEGER NOT NULL COMMENT '失败重试最小秒',
	failure_retry_max_seconds INTEGER NOT NULL COMMENT '失败重试最大秒',
	jitter_ratio DECIMAL(4, 3) NOT NULL COMMENT 'jitter比例',
	verification_status VARCHAR(16) NOT NULL COMMENT '验证状态' DEFAULT 'untested',
	verified_at DATETIME(6) COMMENT '验证时间',
	last_tested_at DATETIME(6) COMMENT '最近tested时间',
	last_test_code VARCHAR(64) COMMENT '最近test编码',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '0',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_quota_sources PRIMARY KEY (id),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_acqu_6ee6 CHECK (acquisition_mode = 'active_http'),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_auth_scheme CHECK (auth_scheme IN ('none','bearer_api_key','x_api_key')),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_fail_3f29 CHECK (failure_retry_min_seconds BETWEEN 10 AND 86400 AND failure_retry_max_seconds BETWEEN failure_retry_min_seconds AND 604800),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_fres_29d0 CHECK (freshness_grace_seconds BETWEEN 0 AND 604800),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_jitter CHECK (jitter_ratio >= 0 AND jitter_ratio <= 0.5),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_poll_0e46 CHECK (poll_interval_seconds BETWEEN 60 AND 604800),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_reso_c4a1 CHECK (resource_mode IN ('prepaid_balance','quota_windows')),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_resp_8dd7 CHECK (max_response_bytes BETWEEN 1 AND 1048576),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_timeout CHECK (timeout_ms BETWEEN 100 AND 30000),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_veri_de6c CHECK (verification_status IN ('untested','verified','failed')),
	CONSTRAINT ck_provider_quota_sources_ck_provider_quota_sources_veri_a383 CHECK (enabled = 0 OR verified_at IS NOT NULL),
	CONSTRAINT ck_provider_quota_sources_enterprise_execution CHECK (enabled = 0 OR scope = 'enterprise'),
	CONSTRAINT fk_provider_quota_sources_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_quota_sources_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT uq_provider_quota_sources_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_provider_quota_sources_name UNIQUE (scope_key, provider_id, name)
) COMMENT='供应商额度数据源' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_statement_items (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	batch_id BIGINT NOT NULL COMMENT '批次ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	external_id VARCHAR(255) NOT NULL COMMENT '外部ID',
	item_kind VARCHAR(32) NOT NULL COMMENT '明细种类',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	upstream_usage JSON COMMENT '上游用量(JSON)',
	input_tokens BIGINT COMMENT '输入Token数',
	output_tokens BIGINT COMMENT '输出Token数',
	cache_read_tokens BIGINT COMMENT '缓存读取Token数',
	cache_creation_tokens BIGINT COMMENT '缓存创建Token数',
	reasoning_tokens BIGINT COMMENT '推理Token数',
	upstream_amount DECIMAL(24, 12) COMMENT '上游金额',
	currency VARCHAR(3) COMMENT '币种（ISO 4217）',
	source VARCHAR(32) NOT NULL COMMENT '来源',
	source_reference VARCHAR(512) COMMENT '数据来源说明',
	raw_hash VARCHAR(128) NOT NULL COMMENT '原始载荷哈希',
	payload_redacted JSON COMMENT '脱敏后载荷(JSON)',
	evidence_quality VARCHAR(16) NOT NULL COMMENT '证据质量',
	observed_at DATETIME(6) NOT NULL COMMENT '观测时间',
	confirmed_at DATETIME(6) COMMENT '已确认时间',
	ingested_at DATETIME(6) NOT NULL COMMENT 'ingested时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_statement_items PRIMARY KEY (id),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_amo_ef05 CHECK (upstream_amount IS NULL OR currency IS NOT NULL),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_con_b214 CHECK (confirmed_at IS NULL OR confirmed_at >= observed_at),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_kind CHECK (item_kind IN ('usage','charge','refund','adjustment','balance_observation')),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_period CHECK (period_end > period_start),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_quality CHECK (evidence_quality IN ('exact','estimated','pending','unknown')),
	CONSTRAINT ck_provider_statement_items_provider_statement_items_tokens CHECK ((input_tokens IS NULL OR input_tokens >= 0) AND (output_tokens IS NULL OR output_tokens >= 0) AND (cache_read_tokens IS NULL OR cache_read_tokens >= 0) AND (cache_creation_tokens IS NULL OR cache_creation_tokens >= 0) AND (reasoning_tokens IS NULL OR reasoning_tokens >= 0)),
	CONSTRAINT fk_provider_statement_items_account_owner FOREIGN KEY(account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_provider_statement_items_batch FOREIGN KEY(enterprise_id, batch_id) REFERENCES reconciliation_batches (enterprise_id, id),
	CONSTRAINT fk_provider_statement_items_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_provider_statement_items_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_provider_statement_items_external UNIQUE (enterprise_id, account_id, external_id),
	CONSTRAINT uq_provider_statement_items_raw UNIQUE (enterprise_id, account_id, raw_hash)
) COMMENT='供应商对账单明细' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE providers (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	api_base_url VARCHAR(512) NOT NULL COMMENT 'API基础URL',
	provider_type VARCHAR(64) NOT NULL COMMENT '供应商类型',
	builtin_provider_code VARCHAR(64) COMMENT 'builtin供应商编码',
	adapter_config JSON COMMENT '适配器配置(JSON)',
	request_timeout_ms INTEGER NOT NULL COMMENT '请求超时毫秒',
	probe_enabled BOOL NOT NULL COMMENT '是否启用探测' DEFAULT '1',
	probe_recovery_minutes INTEGER NOT NULL COMMENT '探测恢复分钟数' DEFAULT '10',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_providers PRIMARY KEY (id),
	CONSTRAINT ck_providers_providers_probe_recovery_minutes CHECK (probe_recovery_minutes BETWEEN 1 AND 1440),
	CONSTRAINT ck_providers_providers_request_timeout CHECK (request_timeout_ms BETWEEN 100 AND 300000),
	CONSTRAINT ck_providers_providers_scope CHECK (scope = 'enterprise'),
	CONSTRAINT ck_providers_providers_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_providers_providers_status CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_providers_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_providers_id_scope UNIQUE (id, scope_key),
	CONSTRAINT uq_providers_scope_code UNIQUE (scope_key, code)
) COMMENT='供应商/协议配置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE reconciliation_batches (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	batch_key VARCHAR(64) NOT NULL COMMENT '批次键',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	source VARCHAR(32) NOT NULL COMMENT '来源',
	source_reference VARCHAR(512) COMMENT '数据来源说明',
	input_watermark VARCHAR(255) NOT NULL COMMENT '输入水位',
	output_watermark VARCHAR(255) COMMENT '输出水位',
	matcher_rule_version VARCHAR(64) NOT NULL COMMENT 'matcher规则版本',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	input_record_count BIGINT NOT NULL COMMENT '输入记录数量' DEFAULT '0',
	matched_record_count BIGINT NOT NULL COMMENT '已匹配记录数量' DEFAULT '0',
	adjustment_record_count BIGINT NOT NULL COMMENT 'adjustment记录数量' DEFAULT '0',
	started_at DATETIME(6) NOT NULL COMMENT '开始时间',
	completed_at DATETIME(6) COMMENT '完成时间',
	last_error_code VARCHAR(64) COMMENT '最近错误码',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_reconciliation_batches PRIMARY KEY (id),
	CONSTRAINT ck_reconciliation_batches_reconciliation_batches_complet_65d0 CHECK (completed_at IS NULL OR completed_at >= started_at),
	CONSTRAINT ck_reconciliation_batches_reconciliation_batches_counts CHECK (input_record_count >= 0 AND matched_record_count >= 0 AND adjustment_record_count >= 0),
	CONSTRAINT ck_reconciliation_batches_reconciliation_batches_period CHECK (period_end > period_start),
	CONSTRAINT ck_reconciliation_batches_reconciliation_batches_status CHECK (status IN ('pending','running','completed','failed','cancelled')),
	CONSTRAINT ck_reconciliation_batches_reconciliation_batches_terminal_time CHECK ((status IN ('pending','running') AND completed_at IS NULL) OR (status IN ('completed','failed','cancelled') AND completed_at IS NOT NULL)),
	CONSTRAINT fk_reconciliation_batches_account_owner FOREIGN KEY(account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_reconciliation_batches_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_reconciliation_batches_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_reconciliation_batches_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_reconciliation_batches_key UNIQUE (enterprise_id, batch_key),
	CONSTRAINT uq_reconciliation_batches_replay UNIQUE (enterprise_id, account_id, source, input_watermark, matcher_rule_version)
) COMMENT='对账批次' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE reconciliation_matches (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	batch_id BIGINT NOT NULL COMMENT '批次ID',
	match_key VARCHAR(64) NOT NULL COMMENT '匹配键',
	statement_item_id BIGINT NOT NULL COMMENT '结算单明细ID',
	usage_record_id BIGINT COMMENT '用量记录ID',
	usage_cost_entry_id BIGINT COMMENT '用量成本分录ID',
	supersedes_match_id BIGINT COMMENT 'supersedes匹配ID',
	matcher_rule_version VARCHAR(64) NOT NULL COMMENT 'matcher规则版本',
	match_quality VARCHAR(16) NOT NULL COMMENT '匹配质量',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	allocation_scope VARCHAR(16) NOT NULL COMMENT '分摊范围',
	matched_tokens BIGINT COMMENT '已匹配Token数',
	matched_amount DECIMAL(24, 12) COMMENT '已匹配金额',
	discrepancy DECIMAL(24, 12) COMMENT '差异金额',
	currency VARCHAR(3) COMMENT '币种（ISO 4217）',
	difference_type VARCHAR(32) NOT NULL COMMENT 'difference类型',
	note VARCHAR(512) COMMENT '备注',
	evidence_snapshot JSON NOT NULL COMMENT '证据快照(JSON)',
	matched_at DATETIME(6) NOT NULL COMMENT '已匹配时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_reconciliation_matches PRIMARY KEY (id),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_allocat_11ed CHECK (allocation_scope IN ('request','account','period')),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_amount_currency CHECK ((matched_amount IS NULL AND discrepancy IS NULL) OR currency IS NOT NULL),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_cost_en_e167 CHECK (usage_cost_entry_id IS NULL OR status = 'confirmed'),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_difference_type CHECK (difference_type IN ('payg_statement','subscription_fixed_fee','fx','unallocated','other')),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_quality CHECK (match_quality IN ('exact','estimated','pending','unknown')),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_status CHECK (status IN ('proposed','confirmed','rejected','superseded')),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_tokens CHECK (matched_tokens IS NULL OR matched_tokens >= 0),
	CONSTRAINT ck_reconciliation_matches_reconciliation_matches_usage_scope CHECK ((allocation_scope = 'request' AND usage_record_id IS NOT NULL) OR (allocation_scope IN ('account','period') AND usage_record_id IS NULL)),
	CONSTRAINT fk_reconciliation_matches_batch FOREIGN KEY(enterprise_id, batch_id) REFERENCES reconciliation_batches (enterprise_id, id),
	CONSTRAINT fk_reconciliation_matches_cost_entry FOREIGN KEY(enterprise_id, usage_cost_entry_id) REFERENCES usage_cost_entries (enterprise_id, id),
	CONSTRAINT fk_reconciliation_matches_statement FOREIGN KEY(enterprise_id, statement_item_id) REFERENCES provider_statement_items (enterprise_id, id),
	CONSTRAINT fk_reconciliation_matches_supersedes FOREIGN KEY(enterprise_id, supersedes_match_id) REFERENCES reconciliation_matches (enterprise_id, id),
	CONSTRAINT fk_reconciliation_matches_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_reconciliation_matches_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_reconciliation_matches_key UNIQUE (enterprise_id, match_key)
) COMMENT='对账匹配结果' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE request_audit_entries (
	id VARCHAR(32) NOT NULL COMMENT '主键ID',
	sequence INTEGER NOT NULL COMMENT 'sequence',
	enterprise_id INTEGER COMMENT '所属企业ID',
	user_id INTEGER COMMENT '用户ID',
	access_key_id BIGINT COMMENT '访问密钥ID',
	request_id VARCHAR(64) COMMENT '请求ID',
	trace_id VARCHAR(64) COMMENT '与客户端响应一致的追踪 ID',
	response_provider_id INTEGER COMMENT '最终响应实际供应商 ID',
	upstream_response JSON COMMENT '已补 trace_id 的映射前错误正文或错误帧',
	client_response JSON COMMENT '实际发送给客户端的错误正文或错误帧',
	mapped_rule_ids JSON COMMENT '本次响应命中的错误映射规则 ID',
	validation_request_id VARCHAR(64) COMMENT '校验请求ID',
	protocol VARCHAR(32) NOT NULL COMMENT 'protocol',
	request_model VARCHAR(128) COMMENT '请求模型',
	streaming BOOL NOT NULL COMMENT 'streaming' DEFAULT '0',
	replayed BOOL NOT NULL COMMENT 'replayed' DEFAULT '0',
	stage VARCHAR(32) NOT NULL COMMENT '阶段',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	gateway_status VARCHAR(32) COMMENT '网关状态',
	http_status INTEGER COMMENT 'HTTP状态码',
	reason VARCHAR(64) COMMENT '原因',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	finished_at DATETIME(6) COMMENT '结束时间',
	CONSTRAINT pk_request_audit_entries PRIMARY KEY (id)
) COMMENT='代理请求入口审计查询投影' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE request_audit_events (
	entry_id VARCHAR(32) NOT NULL COMMENT '分录ID',
	sequence INTEGER NOT NULL COMMENT 'sequence',
	enterprise_id INTEGER COMMENT '所属企业ID',
	snapshot JSON NOT NULL COMMENT '快照(JSON)',
	projected_at DATETIME(6) COMMENT 'projected时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_request_audit_events PRIMARY KEY (entry_id, sequence)
) COMMENT='代理请求审计持久事件交付' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE roles (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	name VARCHAR(64) NOT NULL COMMENT '角色名称',
	code VARCHAR(64) NOT NULL COMMENT '角色编码，同企业下唯一',
	description VARCHAR(256) COMMENT '描述',
	permissions JSON COMMENT '权限列表(JSON)',
	is_system BOOL NOT NULL COMMENT '是否系统内置',
	is_active BOOL NOT NULL COMMENT '是否启用',
	enterprise_id INTEGER COMMENT '所属企业ID',
	created_by INTEGER COMMENT '创建人用户ID',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_roles PRIMARY KEY (id),
	CONSTRAINT fk_roles_created_by_users FOREIGN KEY(created_by) REFERENCES users (id),
	CONSTRAINT fk_roles_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_role_code_enterprise UNIQUE (code, enterprise_id)
) COMMENT='自定义角色' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE routing_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	targets JSON NOT NULL COMMENT 'targets',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	revision INTEGER NOT NULL COMMENT '修订号',
	enabled BOOL NOT NULL COMMENT '是否启用',
	priority INTEGER NOT NULL COMMENT '优先级',
	condition_type VARCHAR(16) NOT NULL COMMENT '条件类型',
	condition_config JSON NOT NULL COMMENT 'condition配置(JSON)',
	target_pool_id BIGINT NOT NULL COMMENT '目标池ID',
	target_provider_id INTEGER NOT NULL COMMENT '目标供应商ID',
	traffic_percent INTEGER NOT NULL COMMENT '流量百分比',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	published_at DATETIME(6) COMMENT '发布时间',
	published_by_user_id INTEGER COMMENT '发布人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_routing_policies PRIMARY KEY (id),
	CONSTRAINT ck_routing_policies_ck_routing_policies_condition CHECK (condition_type IN ('model','access_key','default')),
	CONSTRAINT ck_routing_policies_ck_routing_policies_revision CHECK (revision > 0),
	CONSTRAINT ck_routing_policies_ck_routing_policies_scope_type CHECK (scope_type = 'enterprise'),
	CONSTRAINT ck_routing_policies_ck_routing_policies_status CHECK (status IN ('draft','active','disabled','retired')),
	CONSTRAINT ck_routing_policies_ck_routing_policies_traffic CHECK (traffic_percent BETWEEN 1 AND 100),
	CONSTRAINT fk_routing_collection_owner FOREIGN KEY(enterprise_id, collection_id) REFERENCES model_collections (enterprise_id, id),
	CONSTRAINT fk_routing_policies_collection_id_model_collections FOREIGN KEY(collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_routing_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_routing_policies_published_by_user_id_users FOREIGN KEY(published_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_routing_policies_target_pool FOREIGN KEY(target_pool_id, target_provider_id, scope_key) REFERENCES account_pools (id, provider_id, scope_key),
	CONSTRAINT uq_routing_policies_scope_code_revision UNIQUE (scope_key, code, revision)
) COMMENT='路由策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE sla_operation_jobs (
	id VARCHAR(36) NOT NULL COMMENT '主键ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	job_type VARCHAR(16) NOT NULL COMMENT '任务类型',
	target_type VARCHAR(32) NOT NULL COMMENT '目标类型',
	target_id BIGINT COMMENT '目标ID',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	request_hash VARCHAR(64) NOT NULL COMMENT '请求哈希',
	requested_by INTEGER NOT NULL COMMENT '请求人用户ID',
	filter_snapshot JSON NOT NULL COMMENT '过滤条件快照(JSON)',
	result_snapshot JSON COMMENT 'result快照(JSON)',
	output_format VARCHAR(16) COMMENT '输出格式',
	object_key VARCHAR(512) COMMENT '对象存储键',
	file_sha256 VARCHAR(64) COMMENT '文件SHA256',
	error_code VARCHAR(64) COMMENT '错误码',
	error_detail TEXT COMMENT '错误详情',
	started_at DATETIME(6) COMMENT '开始时间',
	finished_at DATETIME(6) COMMENT '结束时间',
	expires_at DATETIME(6) COMMENT '过期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_sla_operation_jobs PRIMARY KEY (id),
	CONSTRAINT ck_sla_operation_jobs_sla_operation_jobs_format CHECK (output_format IS NULL OR output_format IN ('csv','json')),
	CONSTRAINT ck_sla_operation_jobs_sla_operation_jobs_shape CHECK ((job_type = 'probe' AND target_type IN ('provider_account','account_pool') AND target_id IS NOT NULL AND output_format IS NULL) OR (job_type = 'report' AND target_type = 'report' AND target_id IS NULL AND output_format IS NOT NULL)),
	CONSTRAINT ck_sla_operation_jobs_sla_operation_jobs_status CHECK (status IN ('queued','running','succeeded','failed','expired')),
	CONSTRAINT ck_sla_operation_jobs_sla_operation_jobs_target CHECK (target_type IN ('provider_account','account_pool','report')),
	CONSTRAINT ck_sla_operation_jobs_sla_operation_jobs_type CHECK (job_type IN ('probe','report')),
	CONSTRAINT fk_sla_operation_jobs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_sla_operation_jobs_requested_by_users FOREIGN KEY(requested_by) REFERENCES users (id),
	CONSTRAINT uq_sla_operation_jobs_request UNIQUE (requested_by, idempotency_key)
) COMMENT='SLA 运维任务' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE sso_configs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	credential_id BIGINT COMMENT '凭证ID',
	provider_type VARCHAR(16) NOT NULL COMMENT '供应商类型',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	client_id VARCHAR(255) NOT NULL COMMENT 'OAuth客户端ID',
	scopes VARCHAR(512) NOT NULL COMMENT '授权范围',
	redirect_uri VARCHAR(1024) NOT NULL COMMENT '回调URI',
	issuer_url VARCHAR(1024) COMMENT '签发方URL',
	discovery_url VARCHAR(1024) COMMENT '发现URL',
	authorization_endpoint VARCHAR(1024) COMMENT '授权端点',
	token_endpoint VARCHAR(1024) COMMENT 'Token端点',
	userinfo_endpoint VARCHAR(1024) COMMENT '用户信息端点',
	jwks_uri VARCHAR(1024) COMMENT 'JWKS公钥集URI',
	subject_claim VARCHAR(64) NOT NULL COMMENT '主体声明字段',
	email_claim VARCHAR(64) NOT NULL COMMENT '邮箱声明字段',
	require_two_factor BOOL NOT NULL COMMENT 'SSO 登录验证已绑定的双因素认证' DEFAULT '1',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '1',
	priority INTEGER NOT NULL COMMENT '优先级' DEFAULT '0',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_sso_configs PRIMARY KEY (id),
	CONSTRAINT ck_sso_configs_sso_configs_priority CHECK (priority >= 0),
	CONSTRAINT ck_sso_configs_sso_configs_provider_type CHECK (provider_type IN ('oauth','oauth2','oidc')),
	CONSTRAINT fk_sso_configs_credential_owner FOREIGN KEY(credential_id, enterprise_id) REFERENCES credentials (id, enterprise_id),
	CONSTRAINT fk_sso_configs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id) ON DELETE CASCADE,
	CONSTRAINT uq_sso_configs_enterprise_code UNIQUE (enterprise_id, code)
) COMMENT='SSO 单点登录配置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE sticky_bindings (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	pool_id BIGINT NOT NULL COMMENT '账户池ID',
	sticky_key_hash VARBINARY(64) NOT NULL COMMENT '粘性键哈希',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_sticky_bindings PRIMARY KEY (id),
	CONSTRAINT ck_sticky_bindings_ck_sticky_binding_expiry CHECK (expires_at > created_at),
	CONSTRAINT ck_sticky_bindings_ck_sticky_bindings_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_sticky_bindings_ck_sticky_bindings_scope_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT fk_sticky_bindings_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_sticky_bindings_membership_scope FOREIGN KEY(pool_id, account_id, scope_key) REFERENCES account_pool_memberships (pool_id, account_id, scope_key) ON DELETE CASCADE,
	CONSTRAINT uq_sticky_binding UNIQUE (scope_key, pool_id, sticky_key_hash)
) COMMENT='粘性会话绑定' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE token_blacklist (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	jti VARCHAR(128) NOT NULL COMMENT 'Token JTI，唯一',
	user_id INTEGER COMMENT '用户ID',
	expires_at DATETIME(6) NOT NULL COMMENT 'Token 过期时间',
	token_type VARCHAR(16) NOT NULL COMMENT 'Token类型: access/refresh',
	token_family VARCHAR(36) COMMENT 'Token家族ID，用于轮换检测',
	used_at DATETIME(6) COMMENT 'Token使用时间（轮换标记）',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_token_blacklist PRIMARY KEY (id),
	CONSTRAINT fk_token_blacklist_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE SET NULL
) COMMENT='Token黑名单表 - 存储已注销的JWT Token' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_daily (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	bucket_date DATE NOT NULL COMMENT '日期桶',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	total_tokens BIGINT NOT NULL COMMENT '总Token数' DEFAULT '0',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额' DEFAULT '0',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	base_currency VARCHAR(3) COMMENT '本位币（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_daily PRIMARY KEY (id),
	CONSTRAINT ck_usage_daily_usage_daily_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_usage_daily_usage_daily_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 AND quota_eq_amount >= 0),
	CONSTRAINT ck_usage_daily_usage_daily_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_usage_daily_usage_daily_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT fk_usage_daily_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_usage_daily_bucket_dimension UNIQUE (enterprise_id, bucket_date, scope_type, scope_key, dimension_hash)
) COMMENT='用量日聚合' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_hourly (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	bucket_start DATETIME(6) NOT NULL COMMENT '时间桶开始',
	bucket_end DATETIME(6) NOT NULL COMMENT '时间桶结束',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	total_tokens BIGINT NOT NULL COMMENT '总Token数' DEFAULT '0',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额' DEFAULT '0',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	base_currency VARCHAR(3) COMMENT '本位币（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_hourly PRIMARY KEY (id),
	CONSTRAINT ck_usage_hourly_usage_hourly_bucket CHECK (bucket_end > bucket_start),
	CONSTRAINT ck_usage_hourly_usage_hourly_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_usage_hourly_usage_hourly_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 AND quota_eq_amount >= 0),
	CONSTRAINT ck_usage_hourly_usage_hourly_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_usage_hourly_usage_hourly_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT fk_usage_hourly_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_usage_hourly_bucket_dimension UNIQUE (enterprise_id, bucket_start, scope_type, scope_key, dimension_hash)
) COMMENT='用量小时聚合' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_record_archives (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	usage_record_id BIGINT NOT NULL COMMENT '用量记录ID',
	source_accounted_at DATETIME(6) NOT NULL COMMENT '源入账时间',
	storage_tier VARCHAR(16) NOT NULL COMMENT '存储层级' DEFAULT 'warm',
	archive_schema_version INTEGER NOT NULL COMMENT '归档schema版本' DEFAULT '1',
	compressed_payload LONGBLOB COMMENT '压缩载荷',
	payload_sha256 VARBINARY(32) NOT NULL COMMENT '载荷SHA256',
	payload_bytes BIGINT NOT NULL COMMENT '原始载荷字节数',
	stored_bytes BIGINT NOT NULL COMMENT '存储字节数',
	manifest_id VARCHAR(36) COMMENT '归档清单ID',
	cold_exported_at DATETIME(6) COMMENT '冷存储导出时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_usage_record_archives PRIMARY KEY (id),
	CONSTRAINT ck_usage_record_archives_usage_record_archives_payload_location CHECK (
            (
                storage_tier = 'warm'
                AND compressed_payload IS NOT NULL
                AND manifest_id IS NULL
                AND cold_exported_at IS NULL
            )
            OR
            (
                storage_tier = 'cold'
                AND compressed_payload IS NULL
                AND manifest_id IS NOT NULL
                AND cold_exported_at IS NOT NULL
            )
            ),
	CONSTRAINT ck_usage_record_archives_usage_record_archives_sizes CHECK (payload_bytes > 0 AND stored_bytes > 0),
	CONSTRAINT ck_usage_record_archives_usage_record_archives_storage_tier CHECK (storage_tier IN ('warm','cold')),
	CONSTRAINT fk_usage_record_archives_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_usage_record_archives_manifest_id_archive_manifests FOREIGN KEY(manifest_id) REFERENCES archive_manifests (id),
	CONSTRAINT fk_usage_record_archives_usage_record_id_usage_records FOREIGN KEY(usage_record_id) REFERENCES usage_records (id),
	CONSTRAINT uq_usage_record_archives_usage_record UNIQUE (usage_record_id)
) COMMENT='用量记录归档' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_statement_lines (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	statement_id BIGINT NOT NULL COMMENT '结算单ID',
	line_no INTEGER NOT NULL COMMENT '行号',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	source_record_count BIGINT NOT NULL COMMENT '源记录数' DEFAULT '0',
	source_trace_hash VARBINARY(32) NOT NULL COMMENT '源追踪哈希',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	total_tokens BIGINT NOT NULL COMMENT '总Token数' DEFAULT '0',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额' DEFAULT '0',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	base_currency VARCHAR(3) COMMENT '本位币（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_statement_lines PRIMARY KEY (id),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_line_no CHECK (line_no > 0),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 AND quota_eq_amount >= 0),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_period CHECK (period_end > period_start),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_usage_statement_lines_usage_statement_lines_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT fk_usage_statement_lines_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_usage_statement_lines_statement_id_usage_statements FOREIGN KEY(statement_id) REFERENCES usage_statements (id) ON DELETE CASCADE,
	CONSTRAINT uq_usage_statement_lines_dimension UNIQUE (statement_id, dimension_hash),
	CONSTRAINT uq_usage_statement_lines_number UNIQUE (statement_id, line_no)
) COMMENT='用量结算单明细行' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_statements (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	statement_no VARCHAR(64) NOT NULL COMMENT '结算单编号',
	statement_revision INTEGER NOT NULL COMMENT '结算单修订号' DEFAULT '1',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	source_event_watermark VARCHAR(64) NOT NULL COMMENT '来源事件水位',
	generated_at DATETIME(6) COMMENT '生成时间',
	generated_by_user_id INTEGER COMMENT '生成人用户ID',
	budget_utilization DECIMAL(24, 12) COMMENT '预算利用率',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	dimension_hash VARBINARY(32) NOT NULL COMMENT '维度哈希',
	filter_hash VARBINARY(32) NOT NULL COMMENT '过滤条件哈希',
	dimensions JSON NOT NULL COMMENT '聚合维度(JSON)',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	success_count BIGINT NOT NULL COMMENT '成功次数' DEFAULT '0',
	error_count BIGINT NOT NULL COMMENT '错误次数' DEFAULT '0',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	total_tokens BIGINT NOT NULL COMMENT '总Token数' DEFAULT '0',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额' DEFAULT '0',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	base_currency VARCHAR(3) COMMENT '本位币（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_statements PRIMARY KEY (id),
	CONSTRAINT ck_usage_statements_usage_statements_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_usage_statements_usage_statements_measures CHECK (request_count >= 0 AND success_count >= 0 AND error_count >= 0 AND input_tokens >= 0 AND output_tokens >= 0 AND cache_read_tokens >= 0 AND cache_creation_tokens >= 0 AND reasoning_tokens >= 0 AND total_tokens >= 0 AND quota_eq_amount >= 0),
	CONSTRAINT ck_usage_statements_usage_statements_period CHECK (period_end > period_start),
	CONSTRAINT ck_usage_statements_usage_statements_quality CHECK (data_quality IN ('exact','estimated','pending','partial','stale','unknown')),
	CONSTRAINT ck_usage_statements_usage_statements_revision CHECK (statement_revision > 0),
	CONSTRAINT ck_usage_statements_usage_statements_scope CHECK (scope_type IN ('enterprise','department','project','user','access_key','provider','provider_account','account_pool','quota_account')),
	CONSTRAINT ck_usage_statements_usage_statements_status CHECK (status IN ('draft','frozen','published','superseded')),
	CONSTRAINT fk_usage_statements_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_usage_statements_generated_by_user_id_users FOREIGN KEY(generated_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_usage_statements_number UNIQUE (enterprise_id, statement_no),
	CONSTRAINT uq_usage_statements_period_revision UNIQUE (enterprise_id, scope_type, scope_key, period_start, period_end, statement_revision)
) COMMENT='用量结算单' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE user_preferences (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	user_id INTEGER NOT NULL COMMENT '用户ID',
	enterprise_id INTEGER COMMENT '所属企业ID',
	preference_key VARCHAR(64) NOT NULL COMMENT '偏好键',
	preference_value JSON NOT NULL COMMENT '偏好值(JSON)',
	revision INTEGER NOT NULL COMMENT '修订号' DEFAULT '1',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_user_preferences PRIMARY KEY (id),
	CONSTRAINT fk_user_preferences_user_id_users FOREIGN KEY(user_id) REFERENCES users (id) ON DELETE CASCADE,
	CONSTRAINT uq_user_preferences_user_key UNIQUE (user_id, preference_key)
) COMMENT='用户偏好设置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE users (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	username VARCHAR(64) NOT NULL COMMENT '用户名,唯一',
	password_hash VARCHAR(512) NOT NULL COMMENT '密码哈希值',
	email VARCHAR(128) COMMENT '邮箱,唯一',
	employee_no VARCHAR(64) COMMENT '员工工号(OA系统对齐)',
	`role` VARCHAR(32) NOT NULL COMMENT '角色:admin/enterprise_owner/finance_admin/operations_admin/department_admin/project_manager/employee',
	enterprise_id INTEGER COMMENT '所属企业ID',
	department_id INTEGER COMMENT '所属部门ID',
	position VARCHAR(64) COMMENT '职位',
	custom_role_id INTEGER COMMENT '自定义角色ID',
	requests_per_minute INTEGER NOT NULL COMMENT '每分钟最大代理请求数，0表示不限制' DEFAULT '0',
	max_concurrency INTEGER NOT NULL COMMENT '最大代理并发请求数，0表示不限制' DEFAULT '0',
	is_active BOOL NOT NULL COMMENT '是否启用',
	totp_secret TEXT COMMENT 'TOTP 密钥加密信封',
	totp_pending_secret TEXT COMMENT '待确认 TOTP 密钥加密信封',
	totp_pending_expires_at DATETIME(6) COMMENT '绑定确认截止时间',
	totp_last_used_step BIGINT COMMENT '最后使用的 TOTP 时间步',
	totp_failed_attempts INTEGER NOT NULL COMMENT '2FA 连续失败次数' DEFAULT '0',
	totp_locked_until DATETIME(6) COMMENT '2FA 锁定截止时间',
	auth_version INTEGER NOT NULL COMMENT '会话撤销版本' DEFAULT '0',
	failed_login_attempts INTEGER COMMENT '连续登录失败次数',
	locked_until DATETIME(6) COMMENT '锁定截止时间',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	preferred_language VARCHAR(10) COMMENT '语言偏好' DEFAULT 'zh-CN',
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_users PRIMARY KEY (id),
	CONSTRAINT ck_users_ck_users_max_concurrency_nonnegative CHECK (max_concurrency >= 0),
	CONSTRAINT ck_users_ck_users_requests_per_minute_nonnegative CHECK (requests_per_minute >= 0),
	CONSTRAINT fk_users_custom_role_id_roles FOREIGN KEY(custom_role_id) REFERENCES roles (id),
	CONSTRAINT fk_users_department_id_departments FOREIGN KEY(department_id) REFERENCES departments (id),
	CONSTRAINT fk_users_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	UNIQUE (email),
	CONSTRAINT uq_user_enterprise_empno UNIQUE (enterprise_id, employee_no),
	CONSTRAINT uq_users_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_users_id_enterprise UNIQUE (id, enterprise_id)
) COMMENT='用户' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE model_collections (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	code VARCHAR(128) NOT NULL COMMENT '编码',
	price_catalog_id BIGINT COMMENT '价格目录ID',
	display_name VARCHAR(128) NOT NULL COMMENT '显示名称',
	model_family VARCHAR(64) NOT NULL COMMENT '模型族',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_model_collections PRIMARY KEY (id),
	CONSTRAINT ck_model_collections_collection_status CHECK (status IN ('draft','active','disabled')),
	CONSTRAINT fk_collection_price_catalog_owner FOREIGN KEY(enterprise_id, price_catalog_id) REFERENCES quota_eq_rate_catalogs (enterprise_id, id),
	CONSTRAINT fk_model_collections_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_collection_owner_code UNIQUE (enterprise_id, code),
	CONSTRAINT uq_collection_owner_id UNIQUE (enterprise_id, id)
) COMMENT='企业模型集合' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE model_collection_sources (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	account_model_binding_id INTEGER NOT NULL COMMENT '账户模型绑定ID',
	endpoint_identity VARCHAR(64) NOT NULL COMMENT 'endpoint身份',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_model_collection_sources PRIMARY KEY (id),
	CONSTRAINT ck_model_collection_sources_collection_source_status CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_collection_source_binding_owner FOREIGN KEY(enterprise_id, account_model_binding_id) REFERENCES provider_account_models (enterprise_id, id),
	CONSTRAINT fk_collection_source_owner FOREIGN KEY(enterprise_id, collection_id) REFERENCES model_collections (enterprise_id, id),
	CONSTRAINT fk_model_collection_sources_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_collection_source_binding UNIQUE (collection_id, account_model_binding_id)
) COMMENT='集合明确账号来源' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE collection_operations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	actor_id INTEGER NOT NULL COMMENT '操作主体ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	request_digest VARCHAR(64) NOT NULL COMMENT '请求摘要',
	result JSON NOT NULL COMMENT 'result',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_collection_operations PRIMARY KEY (id),
	CONSTRAINT fk_collection_operation_owner FOREIGN KEY(enterprise_id, collection_id) REFERENCES model_collections (enterprise_id, id),
	CONSTRAINT fk_collection_operations_actor_id_users FOREIGN KEY(actor_id) REFERENCES users (id),
	CONSTRAINT fk_collection_operations_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_collection_operation_key UNIQUE (enterprise_id, idempotency_key)
) COMMENT='集合幂等操作回执' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE collection_aliases (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	alias VARCHAR(255) NOT NULL COMMENT '别名',
	normalized_alias VARCHAR(255) COLLATE utf8mb4_bin NOT NULL COMMENT '归一化别名',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	active_alias VARCHAR(255) COLLATE utf8mb4_bin GENERATED ALWAYS AS (CASE WHEN status = 'active' THEN normalized_alias ELSE NULL END) STORED COMMENT '活跃alias',
	normalization_version VARCHAR(32) NOT NULL COMMENT '归一化版本',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_collection_aliases PRIMARY KEY (id),
	CONSTRAINT ck_collection_aliases_collection_alias_status CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_collection_alias_owner FOREIGN KEY(enterprise_id, collection_id) REFERENCES model_collections (enterprise_id, id),
	CONSTRAINT fk_collection_aliases_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_collection_alias_owner_name UNIQUE (enterprise_id, active_alias)
) COMMENT='企业调用别名' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_eq_rate_catalogs (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	base_catalog_id BIGINT COMMENT '草稿基于的已发布目录ID',
	catalog_code VARCHAR(64) NOT NULL COMMENT '目录编码',
	quota_eq_currency VARCHAR(3) NOT NULL COMMENT '部署计价币种；发布后冻结，1 QUOTA-EQ 等于该币种 1 单位' DEFAULT 'CNY',
	version_no INTEGER NOT NULL COMMENT '版本号',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	source_type VARCHAR(32) NOT NULL COMMENT '来源类型',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	effective_from DATETIME(6) NOT NULL COMMENT '生效开始时间',
	effective_to DATETIME(6) COMMENT '生效结束时间',
	checksum VARCHAR(64) COMMENT '校验和',
	published_by_user_id INTEGER COMMENT '发布人用户ID',
	published_at DATETIME(6) COMMENT '发布时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_eq_rate_catalogs PRIMARY KEY (id),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_catalog_currency CHECK (quota_eq_currency IN ('CNY','USD')),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_rate_catalogs_effecti_bd67 CHECK (effective_to IS NULL OR effective_to > effective_from),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_rate_catalogs_publication CHECK ((status = 'draft' AND published_at IS NULL AND published_by_user_id IS NULL) OR (status IN ('published','retired') AND published_at IS NOT NULL AND published_by_user_id IS NOT NULL AND checksum IS NOT NULL)),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_rate_catalogs_source_type CHECK (source_type IN ('official','internal_standard','mixed')),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_rate_catalogs_status CHECK (status IN ('draft','published','retired')),
	CONSTRAINT ck_quota_eq_rate_catalogs_quota_eq_rate_catalogs_version CHECK (version_no > 0),
	CONSTRAINT fk_quota_eq_rate_catalogs_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_quota_eq_rate_catalogs_published_by_user_id_users FOREIGN KEY(published_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_quota_eq_rate_catalogs_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_eq_rate_catalogs_version UNIQUE (enterprise_id, catalog_code, version_no)
) COMMENT='企业模型原价目录版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_eq_model_rates (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	catalog_id BIGINT NOT NULL COMMENT '目录版本ID',
	collection_id BIGINT NOT NULL COMMENT '企业集合ID',
	service_tier VARCHAR(32) NOT NULL COMMENT '服务档位',
	usage_dimension VARCHAR(32) NOT NULL COMMENT '用量维度',
	quantity_unit VARCHAR(16) NOT NULL COMMENT '数量单位',
	unit_size DECIMAL(24, 12) NOT NULL COMMENT '计量单位粒度',
	price_amount DECIMAL(24, 12) NOT NULL COMMENT '每计价单位的模型原币种单价',
	currency VARCHAR(3) NOT NULL COMMENT '币种（ISO 4217）',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间',
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_eq_model_rates PRIMARY KEY (id),
	CONSTRAINT ck_quota_eq_model_rates_quota_eq_model_rates_currency CHECK (currency IN ('CNY','USD')),
	CONSTRAINT ck_quota_eq_model_rates_quota_eq_model_rates_price CHECK (unit_size > 0 AND price_amount >= 0),
	CONSTRAINT ck_quota_eq_model_rates_quota_eq_model_rates_unit_mapping CHECK ((usage_dimension IN ('input_tokens','output_tokens','cache_read_tokens','cache_creation_tokens','reasoning_tokens') AND quantity_unit = 'token') OR (usage_dimension = 'image' AND quantity_unit = 'image') OR (usage_dimension = 'audio_second' AND quantity_unit = 'second')),
	CONSTRAINT fk_quota_eq_model_rates_catalog FOREIGN KEY(enterprise_id, catalog_id) REFERENCES quota_eq_rate_catalogs (enterprise_id, id),
	CONSTRAINT fk_quota_eq_model_rates_collection_id_model_collections FOREIGN KEY(collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_quota_eq_model_rates_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_rates_collection_owner FOREIGN KEY(enterprise_id, collection_id) REFERENCES model_collections (enterprise_id, id),
	CONSTRAINT uq_quota_eq_model_rates_dimension UNIQUE (enterprise_id, catalog_id, collection_id, service_tier, usage_dimension)
) COMMENT='企业模型原币种价格' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_eq_valuation_policies (
	id INTEGER NOT NULL COMMENT '主键ID' DEFAULT '1',
	quota_eq_currency VARCHAR(3) NOT NULL COMMENT '配额等值基准币种' DEFAULT 'CNY',
	locked_at DATETIME(6) COMMENT '锁定时间',
	locked_reason VARCHAR(64) COMMENT '锁定原因',
	updated_by_user_id INTEGER COMMENT '更新人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_eq_valuation_policies PRIMARY KEY (id),
	CONSTRAINT ck_quota_eq_valuation_policies_quota_eq_valuation_policy_6682 CHECK (quota_eq_currency IN ('CNY','USD')),
	CONSTRAINT ck_quota_eq_valuation_policies_quota_eq_valuation_policy_be33 CHECK (id = 1),
	CONSTRAINT fk_quota_eq_valuation_policies_updated_by_user_id_users FOREIGN KEY(updated_by_user_id) REFERENCES users (id)
) COMMENT='配额等值估值策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_eq_conversion_rate_versions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	source_currency VARCHAR(3) NOT NULL COMMENT '来源币种',
	quota_eq_currency VARCHAR(3) NOT NULL COMMENT '配额等值基准币种',
	version_no INTEGER NOT NULL COMMENT '版本号',
	rate DECIMAL(24, 12) NOT NULL COMMENT '汇率',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'published',
	effective_from DATETIME(6) NOT NULL COMMENT '生效开始时间',
	effective_to DATETIME(6) COMMENT '生效结束时间',
	source_reference VARCHAR(512) COMMENT '数据来源说明',
	checksum VARCHAR(64) NOT NULL COMMENT '校验和',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_eq_conversion_rate_versions PRIMARY KEY (id),
	CONSTRAINT ck_quota_eq_conversion_rate_versions_quota_eq_conversion_f182 CHECK (source_currency IN ('CNY','USD') AND quota_eq_currency IN ('CNY','USD')),
	CONSTRAINT ck_quota_eq_conversion_rate_versions_quota_eq_conversion_e340 CHECK (source_currency <> quota_eq_currency),
	CONSTRAINT ck_quota_eq_conversion_rate_versions_quota_eq_conversion_d1e4 CHECK (effective_to IS NULL OR effective_to > effective_from),
	CONSTRAINT ck_quota_eq_conversion_rate_versions_quota_eq_conversion_a639 CHECK (rate > 0),
	CONSTRAINT ck_quota_eq_conversion_rate_versions_quota_eq_conversion_d36e CHECK (status IN ('published','retired')),
	CONSTRAINT fk_quota_eq_conversion_rate_versions_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT uq_quota_eq_conversion_rates_pair_version UNIQUE (source_currency, quota_eq_currency, version_no)
) COMMENT='配额等值币种折算率版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_subscription_products (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	description VARCHAR(512) COMMENT '描述',
	builtin_product_code VARCHAR(64) COMMENT '内置订阅产品编码',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'active',
	created_by_user_id INTEGER COMMENT '创建人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_subscription_products PRIMARY KEY (id),
	CONSTRAINT ck_provider_subscription_products_subscription_products_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_provider_subscription_products_subscription_products__af7f CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_provider_subscription_products_subscription_products_status CHECK (status IN ('active','disabled')),
	CONSTRAINT fk_provider_subscription_products_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_subscription_products_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_subscription_products_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT uq_subscription_products_code UNIQUE (provider_id, scope_key, code),
	CONSTRAINT uq_subscription_products_provider_scope UNIQUE (id, provider_id, scope_key)
) COMMENT='供应商订阅产品' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_subscription_product_versions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	product_id BIGINT NOT NULL COMMENT '产品ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	version_no INTEGER NOT NULL COMMENT '版本号',
	subscription_amount DECIMAL(24, 12) NOT NULL COMMENT '订阅金额',
	payment_currency VARCHAR(3) NOT NULL COMMENT '付款币种',
	billing_interval VARCHAR(16) NOT NULL COMMENT '计费间隔单位',
	billing_interval_count INTEGER NOT NULL COMMENT '计费间隔数量' DEFAULT '1',
	custom_billing_rrule VARCHAR(1024) COMMENT '自定义计费周期规则(RRULE)',
	formula_version VARCHAR(32) NOT NULL COMMENT '公式版本' DEFAULT 'subscription-product-v1',
	source_reference VARCHAR(512) COMMENT '数据来源说明',
	status VARCHAR(16) NOT NULL COMMENT '状态' DEFAULT 'draft',
	checksum VARCHAR(64) COMMENT '校验和',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	published_by_user_id INTEGER COMMENT '发布人用户ID',
	published_at DATETIME(6) COMMENT '发布时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_subscription_product_versions PRIMARY KEY (id),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_bba0 CHECK (subscription_amount > 0),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_2231 CHECK (billing_interval IN ('daily','weekly','monthly','quarterly','yearly','custom')),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_becb CHECK (billing_interval_count > 0),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_227f CHECK (version_no > 0),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_6280 CHECK ((status = 'draft' AND checksum IS NULL AND published_at IS NULL AND published_by_user_id IS NULL) OR (status IN ('published','retired') AND checksum IS NOT NULL AND published_at IS NOT NULL AND published_by_user_id IS NOT NULL)),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_7bed CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_8141 CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_provider_subscription_product_versions_subscription_p_c10e CHECK (status IN ('draft','published','retired')),
	CONSTRAINT fk_provider_subscription_product_versions_created_by_use_ab31 FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_subscription_product_versions_enterprise_id__327e FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_subscription_product_versions_published_by_u_809e FOREIGN KEY(published_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_subscription_product_versions_product FOREIGN KEY(product_id, provider_id, scope_key) REFERENCES provider_subscription_products (id, provider_id, scope_key),
	CONSTRAINT uq_subscription_product_versions_identity UNIQUE (id, product_id, provider_id, scope_key),
	CONSTRAINT uq_subscription_product_versions_number UNIQUE (product_id, version_no)
) COMMENT='供应商订阅产品版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_account_cost_versions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	subscription_product_version_id BIGINT COMMENT '订阅产品版本ID',
	version_no INTEGER NOT NULL COMMENT '版本号',
	cost_mode VARCHAR(16) NOT NULL COMMENT '成本模式',
	pricing_strategy VARCHAR(32) COMMENT '定价策略',
	settlement_currency VARCHAR(3) COMMENT '结算币种',
	effective_from DATETIME(6) NOT NULL COMMENT '生效开始时间',
	effective_to DATETIME(6) COMMENT '生效结束时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	formula_version VARCHAR(32) NOT NULL COMMENT '公式版本',
	minimum_charge DECIMAL(24, 12) COMMENT '最低计费',
	subscription_fee_amount DECIMAL(24, 12) COMMENT '订阅费用金额',
	billing_interval VARCHAR(16) COMMENT '计费间隔单位',
	billing_interval_count INTEGER COMMENT '计费间隔数量',
	billing_cycle_anchor_at DATETIME(6) COMMENT '计费周期锚定时间',
	billing_timezone VARCHAR(64) COMMENT '计费时区',
	custom_billing_rrule VARCHAR(1024) COMMENT '自定义计费周期规则(RRULE)',
	recognition_method VARCHAR(40) COMMENT '确认方法',
	recognition_proration_basis VARCHAR(32) COMMENT '确认分摊基准',
	periodic_cost_breakdown JSON COMMENT 'periodic成本breakdown',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	approved_by_user_id INTEGER COMMENT '审批人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_account_cost_versions PRIMARY KEY (id),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_0a98 CHECK (billing_interval IS NULL OR billing_interval IN ('daily','weekly','monthly','quarterly','yearly','custom')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_81f8 CHECK (effective_to IS NULL OR effective_to > effective_from),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_353f CHECK (billing_interval_count IS NULL OR billing_interval_count > 0),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_b15b CHECK (minimum_charge IS NULL OR minimum_charge >= 0),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_mode CHECK (cost_mode IN ('payg','subscription','zero_cost')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_e68c CHECK ((cost_mode = 'payg' AND subscription_product_version_id IS NULL AND pricing_strategy IS NOT NULL AND settlement_currency IS NOT NULL AND subscription_fee_amount IS NULL AND billing_interval IS NULL AND billing_cycle_anchor_at IS NULL) OR (cost_mode = 'subscription' AND subscription_product_version_id IS NOT NULL AND pricing_strategy IS NULL AND settlement_currency IS NOT NULL AND subscription_fee_amount IS NOT NULL AND billing_interval IS NOT NULL AND billing_interval_count IS NOT NULL AND billing_cycle_anchor_at IS NOT NULL AND billing_timezone IS NOT NULL AND recognition_method IS NOT NULL) OR (cost_mode = 'zero_cost' AND subscription_product_version_id IS NULL AND pricing_strategy IS NULL AND settlement_currency IS NULL AND minimum_charge IS NULL AND subscription_fee_amount IS NULL)),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_9774 CHECK (periodic_cost_breakdown IS NULL OR cost_mode = 'subscription'),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_5e77 CHECK (recognition_proration_basis IS NULL OR recognition_proration_basis IN ('equal_calendar_months','actual_service_days','custom')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_666e CHECK (recognition_method IS NULL OR recognition_method IN ('billing_cycle','calendar_month_straight_line','custom_cost_period')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_status CHECK (status IN ('draft','active','retired')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_4b63 CHECK (pricing_strategy IS NULL OR pricing_strategy IN ('dimension_rates','statement_only')),
	CONSTRAINT ck_provider_account_cost_versions_provider_cost_versions_5c94 CHECK (version_no > 0),
	CONSTRAINT fk_provider_account_cost_versions_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_account_cost_versions_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_account_cost_versions_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_provider_cost_versions_account_owner FOREIGN KEY(provider_account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_provider_cost_versions_subscription_product_version FOREIGN KEY(subscription_product_version_id) REFERENCES provider_subscription_product_versions (id),
	CONSTRAINT uq_provider_cost_versions_account_version UNIQUE (provider_account_id, version_no),
	CONSTRAINT uq_provider_cost_versions_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='供应商账户成本版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_account_cost_rate_lines (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	cost_version_id BIGINT NOT NULL COMMENT '成本版本ID',
	provider_model_id INTEGER COMMENT '供应商模型ID',
	provider_model_key INTEGER GENERATED ALWAYS AS (COALESCE(provider_model_id, 0)) STORED NOT NULL COMMENT '供应商模型键',
	service_tier VARCHAR(32) NOT NULL COMMENT '服务档位',
	usage_dimension VARCHAR(32) NOT NULL COMMENT '用量维度',
	quantity_unit VARCHAR(16) NOT NULL COMMENT '数量单位',
	unit_size DECIMAL(24, 12) NOT NULL COMMENT '计量单位粒度',
	settlement_unit_rate DECIMAL(24, 12) NOT NULL COMMENT '结算单位费率',
	band_start_quantity DECIMAL(24, 12) COMMENT '阶梯起始量',
	band_start_key DECIMAL(24, 12) GENERATED ALWAYS AS (COALESCE(band_start_quantity, 0)) STORED NOT NULL COMMENT 'band开始键',
	band_end_quantity DECIMAL(24, 12) COMMENT '阶梯结束量',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_account_cost_rate_lines PRIMARY KEY (id),
	CONSTRAINT ck_provider_account_cost_rate_lines_provider_cost_rate_l_cfc7 CHECK (band_end_quantity IS NULL OR band_end_quantity > band_start_key),
	CONSTRAINT ck_provider_account_cost_rate_lines_provider_cost_rate_l_93c3 CHECK (quantity_unit IN ('token','request','image','second')),
	CONSTRAINT ck_provider_account_cost_rate_lines_provider_cost_rate_l_5633 CHECK (settlement_unit_rate >= 0),
	CONSTRAINT ck_provider_account_cost_rate_lines_provider_cost_rate_l_96e1 CHECK (unit_size > 0),
	CONSTRAINT fk_provider_account_cost_rate_lines_provider_model_id_pr_d005 FOREIGN KEY(provider_model_id) REFERENCES provider_models (id),
	CONSTRAINT fk_provider_cost_rate_lines_version FOREIGN KEY(enterprise_id, cost_version_id) REFERENCES provider_account_cost_versions (enterprise_id, id),
	CONSTRAINT uq_provider_cost_rate_lines_dimension UNIQUE (cost_version_id, provider_model_key, service_tier, usage_dimension, band_start_key),
	CONSTRAINT uq_provider_cost_rate_lines_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='供应商账户成本费率行' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE enterprise_fx_rate_versions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	version_no INTEGER NOT NULL COMMENT '版本号',
	from_currency VARCHAR(3) NOT NULL COMMENT '源币种',
	to_currency VARCHAR(3) NOT NULL COMMENT '目标币种',
	rate DECIMAL(24, 12) NOT NULL COMMENT '汇率',
	source_type VARCHAR(32) NOT NULL COMMENT '来源类型',
	source_reference VARCHAR(512) COMMENT '数据来源说明',
	effective_from DATETIME(6) NOT NULL COMMENT '生效开始时间',
	effective_to DATETIME(6) COMMENT '生效结束时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_enterprise_fx_rate_versions PRIMARY KEY (id),
	CONSTRAINT ck_enterprise_fx_rate_versions_enterprise_fx_versions_interval CHECK (effective_to IS NULL OR effective_to > effective_from),
	CONSTRAINT ck_enterprise_fx_rate_versions_enterprise_fx_versions_rate CHECK (rate > 0),
	CONSTRAINT ck_enterprise_fx_rate_versions_enterprise_fx_versions_so_a563 CHECK (source_type IN ('manual','provider_statement','finance_system')),
	CONSTRAINT ck_enterprise_fx_rate_versions_enterprise_fx_versions_status CHECK (status IN ('draft','published','retired')),
	CONSTRAINT fk_enterprise_fx_rate_versions_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_enterprise_fx_rate_versions_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_enterprise_fx_versions_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_enterprise_fx_versions_pair_version UNIQUE (enterprise_id, from_currency, to_currency, version_no)
) COMMENT='企业汇率版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_window_guardrail_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	window_type VARCHAR(16) NOT NULL COMMENT '窗口类型',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '1',
	reserve_mode VARCHAR(32) NOT NULL COMMENT '预留模式',
	native_balance_floor DECIMAL(24, 12) COMMENT '原生余额floor',
	native_balance_unit VARCHAR(64) COMMENT '原生余额单位',
	safety_ratio DECIMAL(8, 6) NOT NULL COMMENT '安全比例',
	fallback_only BOOL NOT NULL COMMENT '是否仅作回退' DEFAULT '1',
	configured_at DATETIME(6) NOT NULL COMMENT 'configured时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_window_guardrail_policies PRIMARY KEY (id),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrail_8a5c CHECK ((native_balance_floor IS NULL AND native_balance_unit IS NULL) OR (native_balance_floor IS NOT NULL AND native_balance_floor >= 0 AND native_balance_unit IS NOT NULL)),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrails_owner CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrail_8353 CHECK (reserve_mode IN ('observed_only','native_balance_only')),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrail_dd29 CHECK (safety_ratio > 0 AND safety_ratio <= 1),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrails_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_account_window_guardrail_policies_ck_window_guardrails_type CHECK (window_type IN ('five_hour','weekly','monthly','balance')),
	CONSTRAINT fk_account_window_guardrail_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_window_guardrails_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT uq_window_guardrails_account UNIQUE (scope_key, account_id, window_type),
	CONSTRAINT uq_window_guardrails_id_scope UNIQUE (id, scope_key)
) COMMENT='账户窗口护栏策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_usage_cap_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	scope_id BIGINT NOT NULL COMMENT '作用域ID',
	version_no INTEGER NOT NULL COMMENT '版本号',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	effective_from_cycle_key VARCHAR(128) COMMENT '生效起始周期键',
	effective_to_cycle_key VARCHAR(128) COMMENT '生效截止周期键',
	unlisted_provider_mode VARCHAR(16) NOT NULL COMMENT 'unlisted供应商模式' DEFAULT 'deny',
	checksum VARCHAR(64) COMMENT '校验和',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	approved_by_user_id INTEGER COMMENT '审批人用户ID',
	published_at DATETIME(6) COMMENT '发布时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_usage_cap_policies PRIMARY KEY (id),
	CONSTRAINT ck_provider_usage_cap_policies_provider_cap_policies_publication CHECK ((status = 'draft' AND published_at IS NULL) OR (status IN ('published','retired') AND published_at IS NOT NULL AND checksum IS NOT NULL AND approved_by_user_id IS NOT NULL)),
	CONSTRAINT ck_provider_usage_cap_policies_provider_cap_policies_scope_type CHECK (scope_type IN ('enterprise','department','access_key')),
	CONSTRAINT ck_provider_usage_cap_policies_provider_cap_policies_status CHECK (status IN ('draft','published','retired')),
	CONSTRAINT ck_provider_usage_cap_policies_provider_cap_policies_unl_cae0 CHECK (unlisted_provider_mode = 'deny'),
	CONSTRAINT ck_provider_usage_cap_policies_provider_cap_policies_version CHECK (version_no > 0),
	CONSTRAINT fk_provider_usage_cap_policies_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_usage_cap_policies_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_provider_usage_cap_policies_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_provider_cap_policies_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_provider_cap_policies_version UNIQUE (enterprise_id, scope_type, scope_id, version_no)
) COMMENT='供应商用量封顶策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_usage_cap_policy_lines (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	policy_id BIGINT NOT NULL COMMENT '策略ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	ratio DECIMAL(18, 12) NOT NULL COMMENT '比例',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_usage_cap_policy_lines PRIMARY KEY (id),
	CONSTRAINT ck_provider_usage_cap_policy_lines_provider_cap_lines_ratio CHECK (ratio > 0 AND ratio <= 1),
	CONSTRAINT fk_provider_cap_lines_policy FOREIGN KEY(enterprise_id, policy_id) REFERENCES provider_usage_cap_policies (enterprise_id, id),
	CONSTRAINT fk_provider_usage_cap_policy_lines_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_provider_cap_lines_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_provider_cap_lines_provider UNIQUE (policy_id, provider_id)
) COMMENT='供应商用量封顶策略行' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_accounts (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	code VARCHAR(64) NOT NULL COMMENT '编码',
	name VARCHAR(128) NOT NULL COMMENT '名称',
	scope_type VARCHAR(32) NOT NULL COMMENT '作用域类型',
	subject_key VARCHAR(128) NOT NULL COMMENT '主体键',
	parent_quota_account_id BIGINT COMMENT '父额度账户ID',
	department_id INTEGER COMMENT '部门ID',
	project_id INTEGER COMMENT '项目ID',
	project_department_allocation_id BIGINT COMMENT '项目部门分配ID',
	user_id INTEGER COMMENT '用户ID',
	access_key_id BIGINT COMMENT '访问密钥ID',
	warning_threshold_ratio DECIMAL(8, 6) NOT NULL COMMENT '预警阈值比例' DEFAULT '0.800000',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_accounts PRIMARY KEY (id),
	CONSTRAINT ck_quota_accounts_quota_accounts_scope_subject CHECK ((scope_type = 'enterprise' AND department_id IS NULL AND project_id IS NULL AND project_department_allocation_id IS NULL AND user_id IS NULL AND access_key_id IS NULL) OR (scope_type = 'department' AND department_id IS NOT NULL AND project_id IS NULL AND project_department_allocation_id IS NULL AND user_id IS NULL AND access_key_id IS NULL) OR (scope_type = 'project_manager' AND department_id IS NULL AND project_id IS NULL AND project_department_allocation_id IS NULL AND user_id IS NOT NULL AND access_key_id IS NULL) OR (scope_type = 'project' AND department_id IS NULL AND project_id IS NOT NULL AND project_department_allocation_id IS NULL AND user_id IS NULL AND access_key_id IS NULL) OR (scope_type = 'project_department' AND department_id IS NULL AND project_id IS NULL AND project_department_allocation_id IS NOT NULL AND user_id IS NULL AND access_key_id IS NULL) OR (scope_type = 'access_key' AND department_id IS NULL AND project_id IS NULL AND project_department_allocation_id IS NULL AND user_id IS NULL AND access_key_id IS NOT NULL)),
	CONSTRAINT ck_quota_accounts_quota_accounts_scope_type CHECK (scope_type IN ('enterprise','department','project_manager','project','project_department','access_key')),
	CONSTRAINT ck_quota_accounts_quota_accounts_status CHECK (status IN ('active','disabled','closed')),
	CONSTRAINT ck_quota_accounts_quota_accounts_warning_ratio CHECK (warning_threshold_ratio BETWEEN 0 AND 1),
	CONSTRAINT fk_quota_accounts_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_quota_accounts_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_quota_accounts_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_quota_accounts_parent FOREIGN KEY(enterprise_id, parent_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_accounts_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_quota_accounts_project_department FOREIGN KEY(enterprise_id, project_department_allocation_id) REFERENCES project_department_allocations (enterprise_id, id),
	CONSTRAINT fk_quota_accounts_user_id_users FOREIGN KEY(user_id) REFERENCES users (id),
	CONSTRAINT uq_quota_accounts_access_key UNIQUE (enterprise_id, access_key_id),
	CONSTRAINT uq_quota_accounts_enterprise_code UNIQUE (enterprise_id, code),
	CONSTRAINT uq_quota_accounts_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_accounts_enterprise_subject UNIQUE (enterprise_id, subject_key),
	CONSTRAINT uq_quota_accounts_project_department UNIQUE (enterprise_id, project_department_allocation_id)
) COMMENT='额度账户' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_cycle_policies (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	funding_quota_account_id BIGINT COMMENT 'funding额度账户ID',
	period_type VARCHAR(16) NOT NULL COMMENT '期间类型',
	timezone VARCHAR(64) NOT NULL COMMENT '时区',
	anchor_day SMALLINT COMMENT '锚定日',
	anchor_hour SMALLINT NOT NULL COMMENT '锚定小时' DEFAULT '0',
	anchor_minute SMALLINT NOT NULL COMMENT '锚定分钟' DEFAULT '0',
	anchor_month SMALLINT COMMENT '锚定月',
	anchor_weekday SMALLINT COMMENT '锚定星期',
	custom_rrule VARCHAR(1024) COMMENT '自定义周期规则(RRULE)',
	calendar_rule_version VARCHAR(32) NOT NULL COMMENT 'calendar规则版本',
	allocation_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '分配配额等值',
	queue_enabled BOOL NOT NULL COMMENT '是否启用排队' DEFAULT '0',
	enabled BOOL NOT NULL COMMENT '是否启用' DEFAULT '1',
	enabled_account_key BIGINT GENERATED ALWAYS AS (CASE WHEN enabled = 1 THEN quota_account_id ELSE NULL END) STORED COMMENT '启用账户键',
	next_cycle_at DATETIME(6) COMMENT '下次周期时间',
	last_cycle_at DATETIME(6) COMMENT '最近周期时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_cycle_policies PRIMARY KEY (id),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_allocation CHECK (allocation_quota_eq >= 0),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_custom_rule CHECK ((period_type = 'custom' AND custom_rrule IS NOT NULL) OR (period_type <> 'custom' AND custom_rrule IS NULL)),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_day CHECK (anchor_day IS NULL OR anchor_day BETWEEN 1 AND 31),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_hour CHECK (anchor_hour BETWEEN 0 AND 23),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_minute CHECK (anchor_minute BETWEEN 0 AND 59),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_month CHECK (anchor_month IS NULL OR anchor_month BETWEEN 1 AND 12),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_period_type CHECK (period_type IN ('daily','weekly','monthly','quarterly','yearly','custom')),
	CONSTRAINT ck_quota_cycle_policies_quota_cycle_policies_weekday CHECK (anchor_weekday IS NULL OR anchor_weekday BETWEEN 0 AND 6),
	CONSTRAINT fk_quota_cycle_policies_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_cycle_policies_funding FOREIGN KEY(enterprise_id, funding_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT uq_quota_cycle_policies_enabled_account UNIQUE (enterprise_id, enabled_account_key),
	CONSTRAINT uq_quota_cycle_policies_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='额度周期策略' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_cycles (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	policy_id BIGINT NOT NULL COMMENT '策略ID',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	cycle_key VARCHAR(128) NOT NULL COMMENT '周期键',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	credited_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'credited额度等值' DEFAULT '0',
	expired_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '过期额度等值' DEFAULT '0',
	status VARCHAR(40) NOT NULL COMMENT '状态',
	reservation_liability_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '预留liability额度等值' DEFAULT '0',
	released_after_close_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '释放afterclose额度等值' DEFAULT '0',
	late_settled_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'latesettled额度等值' DEFAULT '0',
	started_at DATETIME(6) COMMENT '开始时间',
	completed_at DATETIME(6) COMMENT '完成时间',
	error_code VARCHAR(64) COMMENT '错误码',
	error_message VARCHAR(1024) COMMENT '错误信息',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_cycles PRIMARY KEY (id),
	CONSTRAINT ck_quota_cycles_quota_cycles_amounts CHECK (credited_quota_eq >= 0 AND expired_quota_eq >= 0 AND reservation_liability_quota_eq >= 0 AND released_after_close_quota_eq >= 0 AND late_settled_quota_eq >= 0),
	CONSTRAINT ck_quota_cycles_quota_cycles_interval CHECK (period_end > period_start),
	CONSTRAINT ck_quota_cycles_quota_cycles_status CHECK (status IN ('scheduled','funding_blocked','opening','active','closing','closed','closed_with_pending_liability','failed')),
	CONSTRAINT fk_quota_cycles_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_cycles_policy FOREIGN KEY(enterprise_id, policy_id) REFERENCES quota_cycle_policies (enterprise_id, id),
	CONSTRAINT uq_quota_cycles_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_cycles_policy_key UNIQUE (enterprise_id, policy_id, cycle_key)
) COMMENT='额度周期实例' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_cycle_waiting_requests (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	quota_cycle_id BIGINT NOT NULL COMMENT '额度周期ID',
	released_to_quota_cycle_id BIGINT COMMENT '释放止额度周期ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	quota_account_version INTEGER NOT NULL COMMENT '额度账户版本',
	sequence_no BIGINT NOT NULL COMMENT '序列号',
	state VARCHAR(24) NOT NULL COMMENT '状态机状态',
	active_wait_key VARCHAR(64) GENERATED ALWAYS AS (CASE WHEN state = 'waiting' THEN request_id ELSE NULL END) STORED COMMENT '当前排队键',
	request_metadata JSON NOT NULL COMMENT '请求元数据(JSON)',
	request_payload_hash VARCHAR(64) NOT NULL COMMENT '请求载荷哈希',
	deadline_at DATETIME(6) NOT NULL COMMENT '截止时间',
	released_at DATETIME(6) COMMENT '释放时间',
	failure_code VARCHAR(64) COMMENT '失败码',
	failure_message VARCHAR(1024) COMMENT '失败信息',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_cycle_waiting_requests PRIMARY KEY (id),
	CONSTRAINT ck_quota_cycle_waiting_requests_quota_cycle_waiting_state CHECK (state IN ('waiting','released','retry_required','timed_out','cancelled','failed')),
	CONSTRAINT fk_quota_cycle_waiting_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_quota_cycle_waiting_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_cycle_waiting_blocking_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_quota_cycle_waiting_release_cycle FOREIGN KEY(enterprise_id, released_to_quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_quota_cycle_waiting_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT uq_quota_cycle_waiting_active_request UNIQUE (enterprise_id, active_wait_key),
	CONSTRAINT uq_quota_cycle_waiting_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_cycle_waiting_request UNIQUE (quota_cycle_id, request_id),
	CONSTRAINT uq_quota_cycle_waiting_sequence UNIQUE (quota_cycle_id, sequence_no)
) COMMENT='额度周期排队请求' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_reservations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	attempt_no SMALLINT COMMENT '尝试序号',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	quota_cycle_id BIGINT COMMENT '额度周期ID',
	pricing_rule_id BIGINT COMMENT 'pricing规则ID',
	pricing_rule_checksum VARCHAR(64) COMMENT 'pricing规则校验和',
	provider_id INTEGER COMMENT '供应商ID',
	provider_account_id INTEGER COMMENT '供应商账户ID',
	provider_model_id INTEGER COMMENT '供应商模型ID',
	requested_collection_id BIGINT NOT NULL COMMENT '请求企业集合ID',
	estimate_valuation_policy VARCHAR(32) NOT NULL COMMENT '估算估值策略',
	estimate_valuation_model_id BIGINT COMMENT '估算估值模型ID',
	service_tier VARCHAR(32) NOT NULL COMMENT '服务档位',
	estimate_snapshot JSON NOT NULL COMMENT '估算快照(JSON)',
	estimated_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '估算配额等值',
	authorized_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '已授权配额等值',
	retry_reservation_policy VARCHAR(32) NOT NULL COMMENT '重试预留策略',
	max_billable_attempts SMALLINT NOT NULL COMMENT '最大billable次数',
	settled_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'settled额度等值' DEFAULT '0',
	remaining_reserved_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '剩余预留额度等值',
	released_unused_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '释放unused额度等值' DEFAULT '0',
	overrun_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'overrun额度等值' DEFAULT '0',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	heartbeat_at DATETIME(6) NOT NULL COMMENT '心跳时间',
	settled_at DATETIME(6) COMMENT 'settled时间',
	released_at DATETIME(6) COMMENT '释放时间',
	release_reason VARCHAR(64) COMMENT '释放原因',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_reservations PRIMARY KEY (id),
	CONSTRAINT ck_quota_reservations_quota_reservations_amounts CHECK (estimated_quota_eq >= 0 AND authorized_quota_eq >= estimated_quota_eq AND settled_quota_eq >= 0 AND remaining_reserved_quota_eq >= 0 AND released_unused_quota_eq >= 0 AND overrun_quota_eq >= 0),
	CONSTRAINT ck_quota_reservations_quota_reservations_attempts CHECK (max_billable_attempts > 0),
	CONSTRAINT ck_quota_reservations_quota_reservations_overrun_equation CHECK (overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)),
	CONSTRAINT ck_quota_reservations_quota_reservations_pricing_source CHECK (attempt_no IS NOT NULL AND attempt_no > 0 AND pricing_rule_id IS NOT NULL AND pricing_rule_checksum IS NOT NULL AND provider_id IS NOT NULL AND provider_account_id IS NOT NULL AND provider_model_id IS NOT NULL),
	CONSTRAINT ck_quota_reservations_quota_reservations_release_reason CHECK (release_reason IS NULL OR release_reason IN ('request_terminal','reservation_expired','gateway_no_usage','stream_usage_missing','client_cancelled','stream_transport_failed','confirmed_no_usage','ttl')),
	CONSTRAINT ck_quota_reservations_quota_reservations_status CHECK (status IN ('active','partially_settled','settled','released','expired','late_settled')),
	CONSTRAINT fk_quota_reservations_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_quota_reservations_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_reservations_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_quota_reservations_estimate_valuation_model_id_model__1e95 FOREIGN KEY(estimate_valuation_model_id) REFERENCES model_collections (id),
	CONSTRAINT fk_quota_reservations_pricing_rule FOREIGN KEY(enterprise_id, pricing_rule_id) REFERENCES quota_eq_pricing_rule_versions (enterprise_id, id),
	CONSTRAINT fk_quota_reservations_provider_account_id_provider_accounts FOREIGN KEY(provider_account_id) REFERENCES provider_accounts (id),
	CONSTRAINT fk_quota_reservations_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT fk_quota_reservations_provider_model_id_provider_models FOREIGN KEY(provider_model_id) REFERENCES provider_models (id),
	CONSTRAINT fk_quota_reservations_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT fk_quota_reservations_requested_collection_id_model_collections FOREIGN KEY(requested_collection_id) REFERENCES model_collections (id),
	CONSTRAINT uq_quota_reservations_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_reservations_request_attempt UNIQUE (enterprise_id, request_id, attempt_no)
) COMMENT='额度预留' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE account_window_reservations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	policy_id BIGINT NOT NULL COMMENT '策略ID',
	policy_version INTEGER NOT NULL COMMENT '策略版本',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	attempt_no INTEGER NOT NULL COMMENT '尝试序号',
	window_type VARCHAR(16) NOT NULL COMMENT '窗口类型',
	estimated_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '估算配额等值',
	confirmed_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '已确认配额等值' DEFAULT '0',
	overrun_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'overrun额度等值' DEFAULT '0',
	settlement_quality VARCHAR(32) COMMENT '结算质量',
	window_started_at DATETIME(6) NOT NULL COMMENT '窗口开始时间',
	window_ends_at DATETIME(6) NOT NULL COMMENT '窗口ends时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	heartbeat_at DATETIME(6) NOT NULL COMMENT '心跳时间',
	settled_at DATETIME(6) COMMENT 'settled时间',
	released_at DATETIME(6) COMMENT '释放时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_account_window_reservations PRIMARY KEY (id),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_7fc1 CHECK (estimated_quota_eq >= 0 AND confirmed_quota_eq >= 0 AND overrun_quota_eq >= 0),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_b511 CHECK (attempt_no > 0),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_e7e2 CHECK (window_ends_at > window_started_at),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_3fee CHECK (overrun_quota_eq = GREATEST(confirmed_quota_eq - estimated_quota_eq, 0)),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_84e8 CHECK (
(
    scope = 'system'
    AND enterprise_id IS NULL
    AND scope_key = 'system'
)
OR
(
    scope = 'enterprise'
    AND enterprise_id IS NOT NULL
    AND scope_key = CONCAT('enterprise:', enterprise_id)
)
),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_16fe CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_4e23 CHECK (status IN ('reserved','settled','released','expired','late_settled')),
	CONSTRAINT ck_account_window_reservations_ck_account_window_reserva_4497 CHECK (window_type IN ('five_hour','weekly','monthly','balance')),
	CONSTRAINT fk_account_window_reservations_account_scope FOREIGN KEY(account_id, scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT fk_account_window_reservations_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_account_window_reservations_policy_scope FOREIGN KEY(policy_id, scope_key) REFERENCES account_window_guardrail_policies (id, scope_key),
	CONSTRAINT uq_account_window_reservations_attempt UNIQUE (scope_key, account_id, request_id, attempt_no, window_type),
	CONSTRAINT uq_account_window_reservations_id_scope UNIQUE (id, scope_key)
) COMMENT='账户窗口容量预留' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_usage_cap_reservations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	quota_cycle_id BIGINT NOT NULL COMMENT '额度周期ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	attempt_no INTEGER NOT NULL COMMENT '尝试序号',
	policy_id BIGINT COMMENT '策略ID',
	policy_checksum VARCHAR(64) COMMENT '策略校验和',
	policy_mode VARCHAR(32) NOT NULL COMMENT '策略模式' DEFAULT 'configured',
	ratio_snapshot DECIMAL(18, 12) NOT NULL COMMENT '比例快照(JSON)',
	cycle_issued_quota_eq_snapshot DECIMAL(24, 12) NOT NULL COMMENT '周期issued额度等值快照(JSON)',
	cycle_exemption_quota_eq_snapshot DECIMAL(24, 12) NOT NULL COMMENT '周期豁免额度等值快照(JSON)',
	regular_cap_quota_eq_snapshot DECIMAL(24, 12) NOT NULL COMMENT 'regular封顶额度等值快照(JSON)',
	effective_cap_quota_eq_snapshot DECIMAL(24, 12) NOT NULL COMMENT 'effective封顶额度等值快照(JSON)',
	authorized_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '已授权配额等值',
	settled_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'settled额度等值' DEFAULT '0',
	released_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '释放额度等值' DEFAULT '0',
	overrun_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'overrun额度等值' DEFAULT '0',
	candidate_exempt_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '候选exempt额度等值' DEFAULT '0',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	settled_at DATETIME(6) COMMENT 'settled时间',
	released_at DATETIME(6) COMMENT '释放时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_usage_cap_reservations PRIMARY KEY (id),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_9752 CHECK (cycle_issued_quota_eq_snapshot >= 0 AND cycle_exemption_quota_eq_snapshot >= 0 AND cycle_exemption_quota_eq_snapshot <= cycle_issued_quota_eq_snapshot AND regular_cap_quota_eq_snapshot >= 0 AND effective_cap_quota_eq_snapshot >= 0 AND authorized_quota_eq >= 0 AND settled_quota_eq >= 0 AND released_quota_eq >= 0 AND overrun_quota_eq >= 0 AND candidate_exempt_quota_eq >= 0),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_80d2 CHECK (attempt_no > 0),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_2f7d CHECK (effective_cap_quota_eq_snapshot >= regular_cap_quota_eq_snapshot),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_fb98 CHECK (overrun_quota_eq = GREATEST(settled_quota_eq - authorized_quota_eq, 0)),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_3c99 CHECK ((policy_mode = 'configured' AND policy_id IS NOT NULL AND policy_checksum IS NOT NULL) OR (policy_mode = 'default_key_quota' AND policy_id IS NULL AND policy_checksum IS NULL AND ratio_snapshot = 1)),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_0774 CHECK (ratio_snapshot > 0 AND ratio_snapshot <= 1),
	CONSTRAINT ck_provider_usage_cap_reservations_provider_cap_reservat_de2e CHECK (status IN ('reserved','settled','released','late_settled')),
	CONSTRAINT fk_provider_cap_reservations_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_provider_cap_reservations_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_provider_cap_reservations_policy FOREIGN KEY(enterprise_id, policy_id) REFERENCES provider_usage_cap_policies (enterprise_id, id),
	CONSTRAINT fk_provider_cap_reservations_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT fk_provider_usage_cap_reservations_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_provider_cap_reservations_attempt UNIQUE (enterprise_id, request_id, attempt_no, provider_id),
	CONSTRAINT uq_provider_cap_reservations_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='供应商用量封顶预留' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE provider_usage_cap_projections (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	quota_cycle_id BIGINT NOT NULL COMMENT '额度周期ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	settled_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'settled额度等值' DEFAULT '0',
	inflight_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'inflight额度等值' DEFAULT '0',
	policy_mode VARCHAR(32) NOT NULL COMMENT '策略模式' DEFAULT 'configured',
	regular_cap_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'regular封顶额度等值',
	effective_cap_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '有效封顶配额等值',
	last_usage_record_id BIGINT COMMENT '最近用量记录ID',
	last_reservation_id BIGINT COMMENT '最近预留ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_provider_usage_cap_projections PRIMARY KEY (id),
	CONSTRAINT ck_provider_usage_cap_projections_provider_cap_projectio_e9a0 CHECK (policy_mode IN ('configured','default_key_quota')),
	CONSTRAINT ck_provider_usage_cap_projections_provider_cap_projectio_d78d CHECK (settled_quota_eq >= 0 AND inflight_quota_eq >= 0 AND regular_cap_quota_eq >= 0 AND effective_cap_quota_eq >= regular_cap_quota_eq),
	CONSTRAINT fk_provider_cap_projections_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_provider_cap_projections_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_provider_usage_cap_projections_last_reservation_id_pr_f319 FOREIGN KEY(last_reservation_id) REFERENCES provider_usage_cap_reservations (id),
	CONSTRAINT fk_provider_usage_cap_projections_last_usage_record_id_u_e678 FOREIGN KEY(last_usage_record_id) REFERENCES usage_records (id),
	CONSTRAINT fk_provider_usage_cap_projections_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_provider_cap_projections_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_provider_cap_projections_subject UNIQUE (enterprise_id, access_key_id, quota_cycle_id, provider_id)
) COMMENT='供应商用量封顶投影' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_records (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	provider_attempt_id BIGINT NOT NULL COMMENT '供应商尝试ID',
	accounting_kind VARCHAR(16) NOT NULL COMMENT '核算类型',
	primary_attempt_key BIGINT GENERATED ALWAYS AS (CASE WHEN accounting_kind = 'usage' THEN provider_attempt_id ELSE NULL END) STORED COMMENT '主尝试键',
	fact_key VARCHAR(128) NOT NULL COMMENT '事实键',
	fact_payload_hash VARCHAR(64) NOT NULL COMMENT '事实载荷哈希',
	reversal_of_id BIGINT COMMENT '冲销来源ID',
	replacement_of_id BIGINT COMMENT '替换来源ID',
	correction_group_key VARCHAR(128) COMMENT '更正分组键',
	user_id INTEGER NOT NULL COMMENT '用户ID',
	user_primary_department_id INTEGER NOT NULL COMMENT '用户主部门ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	accounting_scope VARCHAR(16) NOT NULL COMMENT '核算作用域',
	department_id INTEGER COMMENT '部门ID',
	project_id INTEGER COMMENT '项目ID',
	project_department_allocation_id BIGINT COMMENT '项目部门分配ID',
	scope_snapshot JSON NOT NULL COMMENT '作用域快照(JSON)',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_scope_key VARCHAR(128) NOT NULL COMMENT '供应商作用域键',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	account_scope_key VARCHAR(128) NOT NULL COMMENT '账户作用域键',
	client_type VARCHAR(32) NOT NULL COMMENT '客户端类型',
	target_pool_id BIGINT NOT NULL COMMENT '目标池ID',
	route_target_id VARCHAR(64) NOT NULL COMMENT 'route目标ID',
	collection_version INTEGER NOT NULL COMMENT 'collection版本',
	account_model_binding_id INTEGER NOT NULL COMMENT '账户模型绑定ID',
	remote_model_id VARCHAR(255) COLLATE utf8mb4_0900_bin NOT NULL COMMENT 'remote模型ID',
	routing_snapshot JSON NOT NULL COMMENT '路由快照(JSON)',
	requested_model_raw VARCHAR(255) NOT NULL COMMENT '请求原始模型名',
	requested_collection_id BIGINT NOT NULL COMMENT '请求企业集合ID',
	served_collection_id BIGINT NOT NULL COMMENT '实际企业集合ID',
	valuation_model_id BIGINT NOT NULL COMMENT '估值模型ID',
	normalized_service_tier VARCHAR(32) NOT NULL COMMENT '归一化服务档位',
	collection_alias_id BIGINT NOT NULL COMMENT '企业集合调用别名ID',
	quota_eq_rate_catalog_id BIGINT COMMENT '配额等值费率目录ID',
	quota_eq_pricing_rule_id BIGINT COMMENT '额度等值pricing规则ID',
	stream BOOL NOT NULL COMMENT '是否流式' DEFAULT '0',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '1',
	input_tokens BIGINT NOT NULL COMMENT '输入Token数' DEFAULT '0',
	output_tokens BIGINT NOT NULL COMMENT '输出Token数' DEFAULT '0',
	cache_read_tokens BIGINT NOT NULL COMMENT '缓存读取Token数' DEFAULT '0',
	cache_creation_tokens BIGINT NOT NULL COMMENT '缓存创建Token数' DEFAULT '0',
	reasoning_tokens BIGINT NOT NULL COMMENT '推理Token数' DEFAULT '0',
	additional_usage JSON COMMENT '附加用量(JSON)',
	usage_quality VARCHAR(16) NOT NULL COMMENT '用量质量',
	evidence_mode VARCHAR(32) NOT NULL COMMENT '证据模式',
	evidence_snapshot JSON NOT NULL COMMENT '证据快照(JSON)',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额',
	governance_pricing_snapshot JSON COMMENT 'governancepricing快照(JSON)',
	raw_usage_snapshot JSON NOT NULL COMMENT '原始用量快照(JSON)',
	normalized_quantity_snapshot JSON NOT NULL COMMENT '归一化数量快照(JSON)',
	usage_normalization_version VARCHAR(32) NOT NULL COMMENT '用量归一化版本',
	valuation_formula_version VARCHAR(32) NOT NULL COMMENT '估值公式版本',
	quota_reservation_id BIGINT NOT NULL COMMENT '额度预留ID',
	accounted_at DATETIME(6) NOT NULL COMMENT '入账时间',
	archive_tier VARCHAR(16) NOT NULL COMMENT '归档层级' DEFAULT 'hot',
	archived_at DATETIME(6) COMMENT '归档时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_records PRIMARY KEY (id),
	CONSTRAINT ck_usage_records_usage_records_accounting_kind CHECK (accounting_kind IN ('usage','reversal','replacement')),
	CONSTRAINT ck_usage_records_usage_records_accounting_scope CHECK (accounting_scope IN ('department','project')),
	CONSTRAINT ck_usage_records_usage_records_archive_tier CHECK (archive_tier IN ('hot','warm','cold')),
	CONSTRAINT ck_usage_records_usage_records_correction_shape CHECK ((accounting_kind = 'usage' AND reversal_of_id IS NULL AND replacement_of_id IS NULL) OR (accounting_kind = 'reversal' AND reversal_of_id IS NOT NULL AND replacement_of_id IS NULL) OR (accounting_kind = 'replacement' AND reversal_of_id IS NULL AND replacement_of_id IS NOT NULL)),
	CONSTRAINT ck_usage_records_usage_records_evidence_mode CHECK (evidence_mode IN ('response_usage','vendor_statement','balance_delta','hybrid')),
	CONSTRAINT ck_usage_records_usage_records_pricing_source CHECK (quota_eq_pricing_rule_id IS NOT NULL AND governance_pricing_snapshot IS NOT NULL),
	CONSTRAINT ck_usage_records_usage_records_quota_eq_amount CHECK (quota_eq_amount >= 0),
	CONSTRAINT ck_usage_records_usage_records_request_count CHECK (request_count >= 0),
	CONSTRAINT ck_usage_records_usage_records_requested_valuation_identity CHECK (valuation_model_id = requested_collection_id),
	CONSTRAINT ck_usage_records_usage_records_scope_subject CHECK ((accounting_scope = 'department' AND department_id IS NOT NULL AND project_id IS NULL AND project_department_allocation_id IS NULL) OR (accounting_scope = 'project' AND department_id IS NULL AND project_id IS NOT NULL AND project_department_allocation_id IS NOT NULL)),
	CONSTRAINT ck_usage_records_usage_records_token_quantities CHECK (
input_tokens >= 0
AND output_tokens >= 0
AND cache_read_tokens >= 0
AND cache_creation_tokens >= 0
AND reasoning_tokens >= 0
),
	CONSTRAINT ck_usage_records_usage_records_usage_quality CHECK (usage_quality IN ('exact','estimated')),
	CONSTRAINT fk_usage_records_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_usage_records_account_model_binding_id_provider_accou_0d09 FOREIGN KEY(account_model_binding_id) REFERENCES provider_account_models (id),
	CONSTRAINT fk_usage_records_account_scope FOREIGN KEY(provider_account_id, account_scope_key) REFERENCES provider_accounts (id, scope_key),
	CONSTRAINT fk_usage_records_attempt FOREIGN KEY(enterprise_id, provider_attempt_id) REFERENCES provider_attempts (enterprise_id, id),
	CONSTRAINT fk_usage_records_collection_alias_id_collection_aliases FOREIGN KEY(collection_alias_id) REFERENCES collection_aliases (id),
	CONSTRAINT fk_usage_records_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_usage_records_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_usage_records_pricing_rule FOREIGN KEY(enterprise_id, quota_eq_pricing_rule_id) REFERENCES quota_eq_pricing_rule_versions (enterprise_id, id),
	CONSTRAINT fk_usage_records_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT fk_usage_records_project_department FOREIGN KEY(enterprise_id, project_department_allocation_id) REFERENCES project_department_allocations (enterprise_id, id),
	CONSTRAINT fk_usage_records_provider_scope FOREIGN KEY(provider_id, provider_scope_key) REFERENCES providers (id, scope_key),
	CONSTRAINT fk_usage_records_quota_reservation FOREIGN KEY(enterprise_id, quota_reservation_id) REFERENCES quota_reservations (enterprise_id, id),
	CONSTRAINT fk_usage_records_rate_catalog FOREIGN KEY(enterprise_id, quota_eq_rate_catalog_id) REFERENCES quota_eq_rate_catalogs (enterprise_id, id),
	CONSTRAINT fk_usage_records_replacement FOREIGN KEY(enterprise_id, replacement_of_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT fk_usage_records_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT fk_usage_records_requested_collection_id_model_collections FOREIGN KEY(requested_collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_usage_records_reversal FOREIGN KEY(enterprise_id, reversal_of_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT fk_usage_records_served_collection_id_model_collections FOREIGN KEY(served_collection_id) REFERENCES model_collections (id),
	CONSTRAINT fk_usage_records_target_pool_id_account_pools FOREIGN KEY(target_pool_id) REFERENCES account_pools (id),
	CONSTRAINT fk_usage_records_user_id_users FOREIGN KEY(user_id) REFERENCES users (id),
	CONSTRAINT fk_usage_records_user_primary_department_id_departments FOREIGN KEY(user_primary_department_id) REFERENCES departments (id),
	CONSTRAINT fk_usage_records_valuation_model_id_model_collections FOREIGN KEY(valuation_model_id) REFERENCES model_collections (id),
	CONSTRAINT uq_usage_records_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_usage_records_fact_key UNIQUE (enterprise_id, fact_key),
	CONSTRAINT uq_usage_records_primary_attempt UNIQUE (enterprise_id, primary_attempt_key),
	CONSTRAINT uq_usage_records_replacement UNIQUE (enterprise_id, replacement_of_id),
	CONSTRAINT uq_usage_records_reversal UNIQUE (enterprise_id, reversal_of_id)
) COMMENT='用量事实记录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_transactions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	transaction_no VARCHAR(64) NOT NULL COMMENT '事务编号',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	transaction_type VARCHAR(32) NOT NULL COMMENT '事务类型',
	business_type VARCHAR(32) COMMENT 'business类型',
	source_event_id VARCHAR(128) COMMENT '来源事件ID',
	source_quota_account_id BIGINT COMMENT '来源额度账户ID',
	target_quota_account_id BIGINT COMMENT '目标额度账户ID',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额',
	request_id VARCHAR(64) COMMENT '请求ID',
	usage_record_id BIGINT COMMENT '用量记录ID',
	reservation_id BIGINT COMMENT '预留ID',
	quota_cycle_id BIGINT COMMENT '额度周期ID',
	operator_user_id INTEGER COMMENT '操作人用户ID',
	actor_type VARCHAR(16) NOT NULL COMMENT '操作主体类型',
	event_code VARCHAR(64) NOT NULL COMMENT '事件编码',
	operation_reason_id BIGINT COMMENT '运维原因ID',
	operation_reason_scene VARCHAR(64) COMMENT '运维原因scene',
	note VARCHAR(512) COMMENT '备注',
	provider_cap_base_included BOOL NOT NULL COMMENT '供应商封顶本位included' DEFAULT '0',
	provider_cap_exempt BOOL NOT NULL COMMENT '供应商封顶exempt' DEFAULT '0',
	assessment_exempt BOOL NOT NULL COMMENT '是否考核豁免' DEFAULT '0',
	exemption_policy_version VARCHAR(32) COMMENT '豁免策略版本',
	approved_by_user_id INTEGER COMMENT '审批人用户ID',
	approved_at DATETIME(6) COMMENT '审批通过时间',
	reversal_of_id BIGINT COMMENT '冲销来源ID',
	occurred_at DATETIME(6) NOT NULL COMMENT '业务发生时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_transactions PRIMARY KEY (id),
	CONSTRAINT ck_quota_transactions_quota_transactions_actor CHECK (actor_type IN ('user','system','worker','approval')),
	CONSTRAINT ck_quota_transactions_quota_transactions_amount CHECK (quota_eq_amount > 0),
	CONSTRAINT ck_quota_transactions_quota_transactions_event_code CHECK (event_code IN ('access_key_issuance','access_key_return','operator_quota_allocation','operator_quota_reclaim','operator_quota_adjustment_credit','operator_quota_adjustment_debit','approved_manual_credit','temporary_discount_grant','service_compensation_grant','manual_entitlement_grant','project_allocation','project_adjustment_credit','project_adjustment_debit','project_department_initial','project_department_allocation','project_department_reclaim','project_reclaim','quota_cycle_credit','quota_cycle_allocation','cycle_expiry','cycle_post_close_release_expiry','usage_settlement','late_usage_settlement','usage_settlement_reversal')),
	CONSTRAINT ck_quota_transactions_quota_transactions_exemption CHECK (provider_cap_exempt = 0 OR (provider_cap_base_included = 1 AND assessment_exempt = 1 AND exemption_policy_version IS NOT NULL AND approved_by_user_id IS NOT NULL AND approved_at IS NOT NULL)),
	CONSTRAINT ck_quota_transactions_quota_transactions_grant_source CHECK ((transaction_type = 'quota_grant' AND business_type IN ('temporary_discount','service_compensation','manual_entitlement') AND source_event_id IS NOT NULL) OR (transaction_type <> 'quota_grant' AND business_type IS NULL AND source_event_id IS NULL)),
	CONSTRAINT ck_quota_transactions_quota_transactions_operation_reason_pair CHECK ((operation_reason_id IS NULL AND operation_reason_scene IS NULL) OR (operation_reason_id IS NOT NULL AND operation_reason_scene IS NOT NULL)),
	CONSTRAINT ck_quota_transactions_quota_transactions_shape CHECK ((transaction_type IN ('allocation','reclaim') AND source_quota_account_id IS NOT NULL AND target_quota_account_id IS NOT NULL) OR (transaction_type IN ('period_credit','manual_credit','quota_grant') AND source_quota_account_id IS NULL AND target_quota_account_id IS NOT NULL) OR (transaction_type IN ('usage_settlement','late_usage_settlement','expiry') AND source_quota_account_id IS NOT NULL AND target_quota_account_id IS NULL) OR transaction_type IN ('adjustment','reversal')),
	CONSTRAINT ck_quota_transactions_quota_transactions_type CHECK (transaction_type IN ('period_credit','manual_credit','allocation','usage_settlement','reclaim','expiry','adjustment','reversal','late_usage_settlement','quota_grant')),
	CONSTRAINT fk_quota_transactions_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_quota_transactions_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_quota_transactions_operation_reason FOREIGN KEY(enterprise_id, operation_reason_id, operation_reason_scene) REFERENCES operation_reason_codes (enterprise_id, id, scene),
	CONSTRAINT fk_quota_transactions_operator_user_id_users FOREIGN KEY(operator_user_id) REFERENCES users (id),
	CONSTRAINT fk_quota_transactions_reservation FOREIGN KEY(enterprise_id, reservation_id) REFERENCES quota_reservations (enterprise_id, id),
	CONSTRAINT fk_quota_transactions_reversal FOREIGN KEY(enterprise_id, reversal_of_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_quota_transactions_source FOREIGN KEY(enterprise_id, source_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_transactions_target FOREIGN KEY(enterprise_id, target_quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_transactions_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_quota_transactions_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_transactions_grant_source UNIQUE (enterprise_id, business_type, source_event_id),
	CONSTRAINT uq_quota_transactions_idempotency UNIQUE (enterprise_id, idempotency_key),
	CONSTRAINT uq_quota_transactions_no UNIQUE (enterprise_id, transaction_no),
	CONSTRAINT uq_quota_transactions_usage UNIQUE (enterprise_id, usage_record_id)
) COMMENT='额度事务' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_ledger_entries (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	transaction_id BIGINT NOT NULL COMMENT '事务ID',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	entry_no SMALLINT NOT NULL COMMENT '分录序号',
	direction VARCHAR(8) NOT NULL COMMENT '方向：debit/credit 等',
	quota_eq_amount DECIMAL(24, 12) NOT NULL COMMENT '配额等值金额',
	occurred_at DATETIME(6) NOT NULL COMMENT '业务发生时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_ledger_entries PRIMARY KEY (id),
	CONSTRAINT ck_quota_ledger_entries_quota_ledger_entries_amount CHECK (quota_eq_amount > 0),
	CONSTRAINT ck_quota_ledger_entries_quota_ledger_entries_direction CHECK (direction IN ('credit','debit')),
	CONSTRAINT ck_quota_ledger_entries_quota_ledger_entries_entry_no CHECK (entry_no IN (1,2)),
	CONSTRAINT fk_quota_ledger_entries_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_ledger_entries_transaction FOREIGN KEY(enterprise_id, transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT uq_quota_ledger_entries_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_ledger_entries_entry UNIQUE (transaction_id, entry_no)
) COMMENT='额度分录账本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_reservation_events (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	reservation_id BIGINT NOT NULL COMMENT '预留ID',
	event_key VARCHAR(128) NOT NULL COMMENT '事件键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	event_type VARCHAR(32) NOT NULL COMMENT '事件类型',
	reserved_delta_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '预留delta额度等值',
	settled_delta_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'settleddelta额度等值',
	usage_record_id BIGINT COMMENT '用量记录ID',
	quota_transaction_id BIGINT COMMENT '额度事务ID',
	from_status VARCHAR(24) COMMENT '起状态',
	to_status VARCHAR(24) NOT NULL COMMENT '止状态',
	occurred_at DATETIME(6) NOT NULL COMMENT '业务发生时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_reservation_events PRIMARY KEY (id),
	CONSTRAINT ck_quota_reservation_events_quota_reservation_events_set_9d26 CHECK (settled_delta_quota_eq = 0 OR quota_transaction_id IS NOT NULL),
	CONSTRAINT ck_quota_reservation_events_quota_reservation_events_type CHECK (event_type IN ('reserved','reservation_increased','settlement_applied','settlement_reversed','unused_released','expired','late_settlement_applied')),
	CONSTRAINT fk_quota_reservation_events_reservation FOREIGN KEY(enterprise_id, reservation_id) REFERENCES quota_reservations (enterprise_id, id),
	CONSTRAINT fk_quota_reservation_events_transaction FOREIGN KEY(enterprise_id, quota_transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_quota_reservation_events_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_quota_reservation_events_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_reservation_events_key UNIQUE (enterprise_id, event_key),
	CONSTRAINT uq_quota_reservation_events_transaction UNIQUE (enterprise_id, reservation_id, quota_transaction_id)
) COMMENT='额度预留事件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_balance_projections (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	quota_account_id BIGINT NOT NULL COMMENT '额度账户ID',
	credited_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'credited额度等值' DEFAULT '0',
	debited_quota_eq DECIMAL(24, 12) NOT NULL COMMENT 'debited额度等值' DEFAULT '0',
	reserved_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '预留配额等值' DEFAULT '0',
	available_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '可用配额等值' DEFAULT '0',
	overdrawn BOOL NOT NULL COMMENT '是否透支' DEFAULT '0',
	last_ledger_entry_id BIGINT COMMENT '最近账本分录ID',
	last_reservation_event_id BIGINT COMMENT '最近预留事件ID',
	rebuilt_at DATETIME(6) COMMENT 'rebuilt时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_balance_projections PRIMARY KEY (id),
	CONSTRAINT ck_quota_balance_projections_quota_balance_projections_amounts CHECK (credited_quota_eq >= 0 AND debited_quota_eq >= 0 AND reserved_quota_eq >= 0),
	CONSTRAINT ck_quota_balance_projections_quota_balance_projections_equation CHECK (available_quota_eq = credited_quota_eq - debited_quota_eq - reserved_quota_eq),
	CONSTRAINT ck_quota_balance_projections_quota_balance_projections_overdrawn CHECK ((overdrawn = 1 AND available_quota_eq < 0) OR (overdrawn = 0 AND available_quota_eq >= 0)),
	CONSTRAINT fk_quota_balance_projections_account FOREIGN KEY(enterprise_id, quota_account_id) REFERENCES quota_accounts (enterprise_id, id),
	CONSTRAINT fk_quota_balance_projections_last_ledger_entry_id_quota__07b0 FOREIGN KEY(last_ledger_entry_id) REFERENCES quota_ledger_entries (id),
	CONSTRAINT fk_quota_balance_projections_last_reservation_event_id_q_7b86 FOREIGN KEY(last_reservation_event_id) REFERENCES quota_reservation_events (id),
	CONSTRAINT uq_quota_balance_projections_account UNIQUE (enterprise_id, quota_account_id),
	CONSTRAINT uq_quota_balance_projections_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='额度余额投影' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_assessment_exemption_allocations (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	exemption_transaction_id BIGINT NOT NULL COMMENT '豁免事务ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	quota_cycle_id BIGINT NOT NULL COMMENT '额度周期ID',
	usage_record_id BIGINT NOT NULL COMMENT '用量记录ID',
	provider_usage_cap_reservation_id BIGINT NOT NULL COMMENT '供应商用量封顶预留ID',
	candidate_exempt_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '候选exempt额度等值',
	allocated_exempt_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '已分配豁免配额等值',
	allocation_ratio DECIMAL(18, 12) NOT NULL COMMENT '分配比例',
	allocation_order BIGINT NOT NULL COMMENT '分配顺序',
	formula_version VARCHAR(32) NOT NULL COMMENT '公式版本',
	calculation_snapshot JSON NOT NULL COMMENT '计算快照(JSON)',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_assessment_exemption_allocations PRIMARY KEY (id),
	CONSTRAINT ck_quota_assessment_exemption_allocations_quota_assessme_f0c1 CHECK (candidate_exempt_quota_eq > 0 AND allocated_exempt_quota_eq >= 0 AND allocated_exempt_quota_eq <= candidate_exempt_quota_eq),
	CONSTRAINT ck_quota_assessment_exemption_allocations_quota_assessme_336b CHECK (allocation_ratio BETWEEN 0 AND 1),
	CONSTRAINT fk_quota_assessment_exempt_access_key FOREIGN KEY(enterprise_id, access_key_id) REFERENCES access_keys (enterprise_id, id),
	CONSTRAINT fk_quota_assessment_exempt_cap_reservation FOREIGN KEY(enterprise_id, provider_usage_cap_reservation_id) REFERENCES provider_usage_cap_reservations (enterprise_id, id),
	CONSTRAINT fk_quota_assessment_exempt_cycle FOREIGN KEY(enterprise_id, quota_cycle_id) REFERENCES quota_cycles (enterprise_id, id),
	CONSTRAINT fk_quota_assessment_exempt_transaction FOREIGN KEY(enterprise_id, exemption_transaction_id) REFERENCES quota_transactions (enterprise_id, id),
	CONSTRAINT fk_quota_assessment_exempt_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_quota_assessment_exempt_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_assessment_exempt_usage UNIQUE (enterprise_id, exemption_transaction_id, usage_record_id)
) COMMENT='额度考核豁免分配' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE quota_eq_pricing_rule_versions (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	provider_account_id INTEGER COMMENT '供应商账户ID',
	provider_account_key INTEGER GENERATED ALWAYS AS (COALESCE(provider_account_id, 0)) STORED NOT NULL COMMENT '供应商账户键',
	scope_type VARCHAR(24) NOT NULL COMMENT '作用域类型',
	version_no INTEGER NOT NULL COMMENT '版本号',
	pricing_mode VARCHAR(16) NOT NULL COMMENT 'pricing模式',
	native_unit_kind VARCHAR(16) NOT NULL COMMENT '原生单位kind',
	native_unit_code VARCHAR(64) NOT NULL COMMENT '原生单位编码',
	native_to_quota_eq_rate DECIMAL(24, 12) NOT NULL COMMENT '原生单位折算配额等值率',
	upstream_billing_multiplier DECIMAL(24, 12) COMMENT '上游计费multiplier',
	tier_pricing JSON COMMENT '供应商及模型服务档位倍率配置',
	payg_schedule JSON COMMENT '供应商按量计费时区、周历及日期豁免',
	minimum_native_charge DECIMAL(24, 12) NOT NULL COMMENT 'minimum原生charge' DEFAULT '0',
	native_scale INTEGER NOT NULL COMMENT '原生小数位' DEFAULT '12',
	quota_eq_scale INTEGER NOT NULL COMMENT '额度等值小数位' DEFAULT '12',
	rounding_mode VARCHAR(24) NOT NULL COMMENT '舍入模式' DEFAULT 'ROUND_HALF_UP',
	rounding_scope VARCHAR(24) NOT NULL COMMENT '舍入作用域' DEFAULT 'quota_eq_total',
	absolute_tolerance DECIMAL(24, 12) NOT NULL COMMENT 'absolute_tolerance' DEFAULT '0.000000000001',
	formula_version VARCHAR(32) NOT NULL COMMENT '公式版本',
	effective_from DATETIME(6) NOT NULL COMMENT '生效开始时间',
	effective_to DATETIME(6) COMMENT '生效结束时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	checksum VARCHAR(64) COMMENT '校验和',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	published_by_user_id INTEGER COMMENT '发布人用户ID',
	published_at DATETIME(6) COMMENT '发布时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_quota_eq_pricing_rule_versions PRIMARY KEY (id),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_33a4 CHECK (upstream_billing_multiplier IS NULL OR upstream_billing_multiplier > 0),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_901d CHECK (effective_to IS NULL OR effective_to > effective_from),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_1649 CHECK (minimum_native_charge >= 0),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_mode CHECK (pricing_mode IN ('payg','exempt')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_5639 CHECK ((pricing_mode = 'payg' AND native_unit_kind = 'currency' AND upstream_billing_multiplier IS NOT NULL AND minimum_native_charge = 0) OR (pricing_mode = 'exempt' AND native_unit_kind = 'none' AND native_to_quota_eq_rate = 0 AND upstream_billing_multiplier IS NULL AND minimum_native_charge = 0 AND scope_type = 'account_contract' AND provider_account_id IS NOT NULL)),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_83cf CHECK (native_to_quota_eq_rate >= 0),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_da20 CHECK (native_unit_kind IN ('currency','none')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_df52 CHECK ((status = 'draft' AND published_at IS NULL AND published_by_user_id IS NULL AND checksum IS NULL) OR (status IN ('published','retired') AND published_at IS NOT NULL AND published_by_user_id IS NOT NULL AND checksum IS NOT NULL)),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_e7c8 CHECK (rounding_mode IN ('ROUND_DOWN','ROUND_HALF_EVEN','ROUND_HALF_UP','ROUND_UP')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_bc51 CHECK (rounding_scope IN ('component','native_total','quota_eq_total')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_scale CHECK (native_scale BETWEEN 0 AND 18 AND quota_eq_scale BETWEEN 0 AND 18),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_a631 CHECK ((scope_type = 'provider_default' AND provider_account_id IS NULL) OR (scope_type = 'account_contract' AND provider_account_id IS NOT NULL)),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_e80c CHECK (scope_type IN ('provider_default','account_contract')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_status CHECK (status IN ('draft','published','retired')),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_014f CHECK (absolute_tolerance >= 0),
	CONSTRAINT ck_quota_eq_pricing_rule_versions_quota_eq_pricing_rules_version CHECK (version_no > 0),
	CONSTRAINT fk_quota_eq_pricing_rule_versions_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_quota_eq_pricing_rule_versions_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_quota_eq_pricing_rule_versions_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT fk_quota_eq_pricing_rule_versions_published_by_user_id_users FOREIGN KEY(published_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_quota_eq_pricing_rules_account_owner FOREIGN KEY(provider_account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT uq_quota_eq_pricing_rules_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_quota_eq_pricing_rules_scope_version UNIQUE (enterprise_id, provider_id, scope_type, provider_account_key, version_no)
) COMMENT='配额等值计价规则版本' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE subscription_billing_cycles (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	cost_version_id BIGINT NOT NULL COMMENT '成本版本ID',
	subscription_product_version_id BIGINT NOT NULL COMMENT '订阅产品版本ID',
	cycle_no INTEGER NOT NULL COMMENT '周期序号',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	original_fee_amount DECIMAL(24, 12) NOT NULL COMMENT '原始费用金额',
	original_fee_currency VARCHAR(3) NOT NULL COMMENT '原始费用币种',
	fx_rate_version_id BIGINT COMMENT '汇率版本ID',
	fx_rate_to_base DECIMAL(24, 12) NOT NULL COMMENT '兑本位币汇率',
	base_currency VARCHAR(3) NOT NULL COMMENT '本位币（ISO 4217）',
	base_fee_amount DECIMAL(24, 12) NOT NULL COMMENT '基础费用金额',
	total_usage_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '总计用量额度等值' DEFAULT '0',
	allocated_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已分摊本位币成本' DEFAULT '0',
	idle_base_cost DECIMAL(24, 12) NOT NULL COMMENT 'idle本位成本' DEFAULT '0',
	source_statement_item_id BIGINT COMMENT '来源对账明细ID',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	late_arrival_grace_until DATETIME(6) NOT NULL COMMENT '迟到宽限截止时间',
	close_usage_cutoff_id BIGINT COMMENT 'close用量cutoffID',
	close_cursor_usage_record_id BIGINT COMMENT 'closecursor用量记录ID',
	unresolved_attempt_count_at_close INTEGER NOT NULL COMMENT '未解析尝试数量时间close' DEFAULT '0',
	allocation_formula_version VARCHAR(32) NOT NULL COMMENT '分摊公式版本',
	rounding_mode VARCHAR(32) NOT NULL COMMENT '舍入模式',
	rounding_scale INTEGER NOT NULL COMMENT '舍入小数位',
	closed_at DATETIME(6) COMMENT '关账时间',
	closed_by_user_id INTEGER COMMENT '关账人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_subscription_billing_cycles PRIMARY KEY (id),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_alloc_a457 CHECK (allocated_base_cost + idle_base_cost = base_fee_amount),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_amounts CHECK (original_fee_amount >= 0 AND fx_rate_to_base > 0 AND base_fee_amount >= 0 AND total_usage_quota_eq >= 0 AND allocated_base_cost >= 0 AND idle_base_cost >= 0),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_grace CHECK (late_arrival_grace_until >= period_end),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_interval CHECK (period_end > period_start),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_number CHECK (cycle_no > 0),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_status CHECK (status IN ('open','ready','closing','closed','failed')),
	CONSTRAINT ck_subscription_billing_cycles_subscription_cycles_unresolved CHECK (unresolved_attempt_count_at_close >= 0),
	CONSTRAINT fk_subscription_billing_cycles_closed_by_user_id_users FOREIGN KEY(closed_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_subscription_cycles_account_owner FOREIGN KEY(provider_account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_subscription_cycles_cost_version FOREIGN KEY(enterprise_id, cost_version_id) REFERENCES provider_account_cost_versions (enterprise_id, id),
	CONSTRAINT fk_subscription_cycles_fx FOREIGN KEY(enterprise_id, fx_rate_version_id) REFERENCES enterprise_fx_rate_versions (enterprise_id, id),
	CONSTRAINT fk_subscription_cycles_product_version FOREIGN KEY(subscription_product_version_id) REFERENCES provider_subscription_product_versions (id),
	CONSTRAINT uq_subscription_cycles_cost_version_period UNIQUE (cost_version_id, period_start, period_end),
	CONSTRAINT uq_subscription_cycles_enterprise_id UNIQUE (enterprise_id, id)
) COMMENT='订阅计费周期' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE subscription_cost_periods (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	subscription_cycle_id BIGINT NOT NULL COMMENT '订阅周期ID',
	period_no INTEGER NOT NULL COMMENT '期间编号',
	cost_version_id BIGINT NOT NULL COMMENT '成本版本ID',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	recognition_settlement_amount DECIMAL(24, 12) NOT NULL COMMENT 'recognition结算金额',
	settlement_currency VARCHAR(3) NOT NULL COMMENT '结算币种',
	fx_rate_version_id BIGINT COMMENT '汇率版本ID',
	fx_rate_to_base DECIMAL(24, 12) NOT NULL COMMENT '兑本位币汇率',
	recognition_base_amount DECIMAL(24, 12) NOT NULL COMMENT 'recognition本位金额',
	recognition_calculation_snapshot JSON NOT NULL COMMENT 'recognitioncalculation快照(JSON)',
	allocation_formula_version VARCHAR(32) NOT NULL COMMENT '分摊公式版本',
	total_usage_quota_eq DECIMAL(24, 12) NOT NULL COMMENT '总计用量额度等值' DEFAULT '0',
	allocated_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已分摊本位币成本' DEFAULT '0',
	idle_base_cost DECIMAL(24, 12) NOT NULL COMMENT 'idle本位成本' DEFAULT '0',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	late_arrival_grace_until DATETIME(6) NOT NULL COMMENT '迟到宽限截止时间',
	close_usage_cutoff_id BIGINT COMMENT 'close用量cutoffID',
	close_cursor_usage_record_id BIGINT COMMENT 'closecursor用量记录ID',
	unresolved_attempt_count_at_close INTEGER NOT NULL COMMENT '未解析尝试数量时间close' DEFAULT '0',
	closed_at DATETIME(6) COMMENT '关账时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_subscription_cost_periods PRIMARY KEY (id),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_a_c3ac CHECK (allocated_base_cost + idle_base_cost = recognition_base_amount),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_amounts CHECK (recognition_settlement_amount >= 0 AND fx_rate_to_base > 0 AND recognition_base_amount >= 0 AND total_usage_quota_eq >= 0 AND allocated_base_cost >= 0 AND idle_base_cost >= 0),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_i_a828 CHECK (period_end > period_start),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_number CHECK (period_no > 0),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_status CHECK (status IN ('open','ready','closing','closed','failed')),
	CONSTRAINT ck_subscription_cost_periods_subscription_cost_periods_u_5dc2 CHECK (unresolved_attempt_count_at_close >= 0),
	CONSTRAINT fk_subscription_cost_periods_cost_version FOREIGN KEY(enterprise_id, cost_version_id) REFERENCES provider_account_cost_versions (enterprise_id, id),
	CONSTRAINT fk_subscription_cost_periods_cycle FOREIGN KEY(enterprise_id, subscription_cycle_id) REFERENCES subscription_billing_cycles (enterprise_id, id),
	CONSTRAINT fk_subscription_cost_periods_fx FOREIGN KEY(enterprise_id, fx_rate_version_id) REFERENCES enterprise_fx_rate_versions (enterprise_id, id),
	CONSTRAINT uq_subscription_cost_periods_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_subscription_cost_periods_interval UNIQUE (subscription_cycle_id, period_start, period_end),
	CONSTRAINT uq_subscription_cost_periods_number UNIQUE (subscription_cycle_id, period_no)
) COMMENT='订阅成本期间' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_cost_entries (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	entry_id VARCHAR(64) NOT NULL COMMENT '分录ID',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	idempotency_key VARCHAR(128) NOT NULL COMMENT '幂等键',
	payload_hash VARCHAR(64) NOT NULL COMMENT '载荷哈希',
	usage_record_id BIGINT COMMENT '用量记录ID',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	cost_version_id BIGINT COMMENT '成本版本ID',
	subscription_cycle_id BIGINT COMMENT '订阅周期ID',
	subscription_cost_period_id BIGINT COMMENT '订阅成本期间ID',
	entry_type VARCHAR(40) NOT NULL COMMENT '分录类型',
	direction VARCHAR(8) NOT NULL COMMENT '方向：debit/credit 等',
	quota_eq_amount DECIMAL(24, 12) COMMENT '配额等值金额',
	settlement_amount DECIMAL(24, 12) NOT NULL COMMENT '结算币金额',
	settlement_currency VARCHAR(3) NOT NULL COMMENT '结算币种',
	fx_rate_version_id BIGINT COMMENT '汇率版本ID',
	fx_rate_to_base DECIMAL(24, 12) NOT NULL COMMENT '兑本位币汇率',
	base_amount DECIMAL(24, 12) NOT NULL COMMENT '本位币金额',
	base_currency VARCHAR(3) NOT NULL COMMENT '本位币（ISO 4217）',
	calculation_snapshot JSON NOT NULL COMMENT '计算快照(JSON)',
	source_statement_item_id BIGINT COMMENT '来源对账明细ID',
	recognition_basis VARCHAR(32) NOT NULL COMMENT '确认依据',
	reversal_of_id BIGINT COMMENT '冲销来源ID',
	reason_code VARCHAR(64) COMMENT '原因码',
	approved_by_user_id INTEGER COMMENT '审批人用户ID',
	occurred_at DATETIME(6) NOT NULL COMMENT '业务发生时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_cost_entries PRIMARY KEY (id),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_amounts CHECK (settlement_amount >= 0 AND fx_rate_to_base > 0 AND base_amount >= 0),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_direction CHECK (direction IN ('debit','credit')),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_late_variance CHECK (entry_type <> 'late_allocation_variance' OR (usage_record_id IS NULL AND (subscription_cycle_id IS NOT NULL OR subscription_cost_period_id IS NOT NULL))),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_quota_eq CHECK (quota_eq_amount IS NULL OR quota_eq_amount >= 0),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_reason_code CHECK (reason_code IS NULL OR reason_code IN ('usage_fact_reversal','late_usage_correction','late_allocation_control_total','provider_statement_difference')),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_recognition_basis CHECK (recognition_basis IN ('contract_accrual','subscription_allocation','provider_statement')),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_reversal_shape CHECK ((entry_type = 'reversal' AND reversal_of_id IS NOT NULL) OR (entry_type <> 'reversal' AND reversal_of_id IS NULL)),
	CONSTRAINT ck_usage_cost_entries_usage_cost_entries_type CHECK (entry_type IN ('payg_usage','statement_usage','subscription_allocation','subscription_idle','zero_quota_eq_unallocated','late_allocation_variance','reconciliation_adjustment','reversal')),
	CONSTRAINT fk_usage_cost_entries_account_owner FOREIGN KEY(provider_account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_usage_cost_entries_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_usage_cost_entries_cost_period FOREIGN KEY(enterprise_id, subscription_cost_period_id) REFERENCES subscription_cost_periods (enterprise_id, id),
	CONSTRAINT fk_usage_cost_entries_cost_version FOREIGN KEY(enterprise_id, cost_version_id) REFERENCES provider_account_cost_versions (enterprise_id, id),
	CONSTRAINT fk_usage_cost_entries_fx FOREIGN KEY(enterprise_id, fx_rate_version_id) REFERENCES enterprise_fx_rate_versions (enterprise_id, id),
	CONSTRAINT fk_usage_cost_entries_reversal FOREIGN KEY(enterprise_id, reversal_of_id) REFERENCES usage_cost_entries (enterprise_id, id),
	CONSTRAINT fk_usage_cost_entries_subscription_cycle FOREIGN KEY(enterprise_id, subscription_cycle_id) REFERENCES subscription_billing_cycles (enterprise_id, id),
	CONSTRAINT fk_usage_cost_entries_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_usage_cost_entries_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_usage_cost_entries_entry UNIQUE (enterprise_id, entry_id),
	CONSTRAINT uq_usage_cost_entries_idempotency UNIQUE (enterprise_id, idempotency_key)
) COMMENT='用量成本分录' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE usage_cost_projections (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	usage_record_id BIGINT NOT NULL COMMENT '用量记录ID',
	provider_account_id INTEGER NOT NULL COMMENT '供应商账户ID',
	cost_mode VARCHAR(16) NOT NULL COMMENT '成本模式',
	base_currency VARCHAR(3) NOT NULL COMMENT '本位币（ISO 4217）',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	pending_subscription_allocation BOOL NOT NULL COMMENT '待分摊订阅成本' DEFAULT '0',
	reconciliation_status VARCHAR(24) NOT NULL COMMENT '对账状态',
	costing_status VARCHAR(24) NOT NULL COMMENT '成本核算状态',
	failure_code VARCHAR(64) COMMENT '失败码',
	failure_message VARCHAR(1024) COMMENT '失败信息',
	last_cost_entry_id BIGINT COMMENT '最近成本分录ID',
	last_reconciliation_match_id BIGINT COMMENT '最近对账匹配ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_usage_cost_projections PRIMARY KEY (id),
	CONSTRAINT ck_usage_cost_projections_usage_cost_projections_mode CHECK (cost_mode IN ('payg','subscription','zero_cost')),
	CONSTRAINT ck_usage_cost_projections_usage_cost_projections_reconciliation CHECK (reconciliation_status IN ('pending','matched','confirmed','disputed','not_applicable')),
	CONSTRAINT ck_usage_cost_projections_usage_cost_projections_status CHECK (costing_status IN ('pending','valued','failed','not_applicable')),
	CONSTRAINT fk_usage_cost_projections_last_cost_entry_id_usage_cost_entries FOREIGN KEY(last_cost_entry_id) REFERENCES usage_cost_entries (id),
	CONSTRAINT fk_usage_cost_projections_provider_account_id_provider_accounts FOREIGN KEY(provider_account_id) REFERENCES provider_accounts (id),
	CONSTRAINT fk_usage_cost_projections_usage FOREIGN KEY(enterprise_id, usage_record_id) REFERENCES usage_records (enterprise_id, id),
	CONSTRAINT uq_usage_cost_projections_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_usage_cost_projections_usage UNIQUE (enterprise_id, usage_record_id)
) COMMENT='用量成本投影' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE request_cost_projections (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	request_id VARCHAR(64) NOT NULL COMMENT '请求ID',
	base_currency VARCHAR(3) NOT NULL COMMENT '本位币（ISO 4217）',
	recognized_base_cost DECIMAL(24, 12) NOT NULL COMMENT '已确认本位币成本' DEFAULT '0',
	statement_confirmed_base_cost DECIMAL(24, 12) NOT NULL COMMENT '对账确认本位币成本' DEFAULT '0',
	pending_subscription_allocation_count INTEGER NOT NULL COMMENT '待处理订阅分配数量' DEFAULT '0',
	costing_status VARCHAR(24) NOT NULL COMMENT '成本核算状态',
	reconciliation_status VARCHAR(24) NOT NULL COMMENT '对账状态',
	last_cost_entry_id BIGINT COMMENT '最近成本分录ID',
	last_reconciliation_match_id BIGINT COMMENT '最近对账匹配ID',
	rebuilt_at DATETIME(6) COMMENT 'rebuilt时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_request_cost_projections PRIMARY KEY (id),
	CONSTRAINT ck_request_cost_projections_request_cost_projections_pen_931a CHECK (pending_subscription_allocation_count >= 0),
	CONSTRAINT ck_request_cost_projections_request_cost_projections_rec_4382 CHECK (reconciliation_status IN ('pending','matched','confirmed','disputed','not_applicable')),
	CONSTRAINT ck_request_cost_projections_request_cost_projections_status CHECK (costing_status IN ('pending','valued','failed','not_applicable')),
	CONSTRAINT fk_request_cost_projections_last_cost_entry_id_usage_cos_a98f FOREIGN KEY(last_cost_entry_id) REFERENCES usage_cost_entries (id),
	CONSTRAINT fk_request_cost_projections_request FOREIGN KEY(enterprise_id, request_id) REFERENCES gateway_requests (enterprise_id, request_id),
	CONSTRAINT uq_request_cost_projections_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_request_cost_projections_request UNIQUE (enterprise_id, request_id)
) COMMENT='请求成本投影' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE financial_budget_periods (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	scope_type VARCHAR(16) NOT NULL COMMENT '作用域类型',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	department_id INTEGER COMMENT '部门ID',
	project_id INTEGER COMMENT '项目ID',
	period_start DATETIME(6) NOT NULL COMMENT '期间开始时间',
	period_end DATETIME(6) NOT NULL COMMENT '期间结束时间',
	base_currency VARCHAR(3) NOT NULL COMMENT '本位币（ISO 4217）',
	planned_amount DECIMAL(24, 12) NOT NULL COMMENT '计划金额',
	warning_ratio DECIMAL(8, 6) NOT NULL COMMENT '告警比例阈值',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_by_user_id INTEGER NOT NULL COMMENT '创建人用户ID',
	approved_by_user_id INTEGER COMMENT '审批人用户ID',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_financial_budget_periods PRIMARY KEY (id),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_amount CHECK (planned_amount >= 0),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_interval CHECK (period_end > period_start),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_sco_2b54 CHECK ((scope_type = 'enterprise' AND department_id IS NULL AND project_id IS NULL) OR (scope_type = 'department' AND department_id IS NOT NULL AND project_id IS NULL) OR (scope_type = 'project' AND department_id IS NULL AND project_id IS NOT NULL)),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_scope_type CHECK (scope_type IN ('enterprise','department','project')),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_status CHECK (status IN ('draft','active','closed')),
	CONSTRAINT ck_financial_budget_periods_financial_budget_periods_warning CHECK (warning_ratio > 0 AND warning_ratio <= 1),
	CONSTRAINT fk_financial_budget_periods_approved_by_user_id_users FOREIGN KEY(approved_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_financial_budget_periods_created_by_user_id_users FOREIGN KEY(created_by_user_id) REFERENCES users (id),
	CONSTRAINT fk_financial_budget_periods_department FOREIGN KEY(enterprise_id, department_id) REFERENCES departments (enterprise_id, id),
	CONSTRAINT fk_financial_budget_periods_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_financial_budget_periods_project FOREIGN KEY(enterprise_id, project_id) REFERENCES projects (enterprise_id, id),
	CONSTRAINT uq_financial_budget_periods_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_financial_budget_periods_scope_period UNIQUE (enterprise_id, scope_type, scope_key, period_start, period_end)
) COMMENT='财务预算期间' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE subscription_capacity_cycles (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	subscription_cycle_id BIGINT NOT NULL COMMENT '订阅周期ID',
	source_id BIGINT NOT NULL COMMENT '来源ID',
	source_version INTEGER NOT NULL COMMENT '来源版本',
	window_type VARCHAR(24) NOT NULL COMMENT '窗口类型',
	native_resource_code VARCHAR(128) NOT NULL COMMENT '原生资源编码',
	unit VARCHAR(64) NOT NULL COMMENT '计量单位',
	baseline_observation_id BIGINT NOT NULL COMMENT '基线额度观测ID',
	baseline_observed_at DATETIME(6) NOT NULL COMMENT '基线实际观测时间',
	baseline_remaining DECIMAL(24, 12) NOT NULL COMMENT '基线原生剩余额度',
	total_native DECIMAL(24, 12) NOT NULL COMMENT '供应商原生套餐总额',
	reset_at DATETIME(6) COMMENT '重置时间',
	last_remaining DECIMAL(24, 12) NOT NULL COMMENT '最近原生剩余额度',
	last_observed_at DATETIME(6) NOT NULL COMMENT '最近实际观测时间',
	highest_band INTEGER NOT NULL COMMENT '已到达的最高消耗档位',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_subscription_capacity_cycles PRIMARY KEY (id),
	CONSTRAINT ck_subscription_capacity_cycles_capacity_cycles_band CHECK (highest_band IN (0,25,50,75,100)),
	CONSTRAINT ck_subscription_capacity_cycles_capacity_cycles_baseline CHECK (total_native > 0 AND baseline_remaining >= 0 AND baseline_remaining <= total_native),
	CONSTRAINT ck_subscription_capacity_cycles_capacity_cycles_remaining CHECK (last_remaining >= 0 AND last_remaining <= total_native),
	CONSTRAINT ck_subscription_capacity_cycles_capacity_cycles_status CHECK (status IN ('active','completed','replaced','disabled')),
	CONSTRAINT fk_capacity_cycles_account FOREIGN KEY(account_id, enterprise_id) REFERENCES provider_accounts (id, enterprise_id),
	CONSTRAINT fk_capacity_cycles_subscription FOREIGN KEY(enterprise_id, subscription_cycle_id) REFERENCES subscription_billing_cycles (enterprise_id, id),
	CONSTRAINT uq_capacity_cycles_baseline UNIQUE (account_id, baseline_observation_id),
	CONSTRAINT uq_capacity_cycles_owner UNIQUE (enterprise_id, id)
) COMMENT='普通订阅容量观测周期' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE TABLE subscription_capacity_estimates (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	cycle_id BIGINT NOT NULL COMMENT '周期ID',
	threshold_percent INTEGER NOT NULL COMMENT '触发档位百分比',
	observation_id BIGINT NOT NULL COMMENT '观测记录ID',
	observed_at DATETIME(6) NOT NULL COMMENT '观测时间',
	consumed_fraction DECIMAL(24, 12) NOT NULL COMMENT '触发时实际套餐消耗比例',
	sample_native DECIMAL(24, 12) NOT NULL COMMENT '基线到触发时的原生消耗量',
	sample_quota_eq DECIMAL(24, 12) COMMENT '同区间已结算配额等值',
	estimated_total_quota_eq DECIMAL(24, 12) COMMENT '预计整包可消耗配额等值',
	usage_cutoff_id BIGINT COMMENT '估算纳入的最大用量事实ID',
	pending_attempts INTEGER NOT NULL COMMENT '尚待结算的尝试数',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	finalized_at DATETIME(6) COMMENT '容量估算完成时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_subscription_capacity_estimates PRIMARY KEY (id),
	CONSTRAINT ck_subscription_capacity_estimates_capacity_estimates_band CHECK (threshold_percent IN (25,50,75,100)),
	CONSTRAINT ck_subscription_capacity_estimates_capacity_estimates_pending CHECK (pending_attempts >= 0),
	CONSTRAINT ck_subscription_capacity_estimates_capacity_estimates_result CHECK ((status = 'pending' AND sample_quota_eq IS NULL AND estimated_total_quota_eq IS NULL AND finalized_at IS NULL) OR (status = 'ready' AND sample_quota_eq IS NOT NULL AND estimated_total_quota_eq IS NOT NULL AND sample_quota_eq >= 0 AND estimated_total_quota_eq >= 0 AND finalized_at IS NOT NULL) OR (status = 'insufficient' AND sample_quota_eq IS NULL AND estimated_total_quota_eq IS NULL AND finalized_at IS NOT NULL)),
	CONSTRAINT ck_subscription_capacity_estimates_capacity_estimates_sample CHECK (consumed_fraction > 0 AND consumed_fraction <= 1 AND sample_native > 0),
	CONSTRAINT ck_subscription_capacity_estimates_capacity_estimates_status CHECK (status IN ('pending','ready','insufficient')),
	CONSTRAINT fk_capacity_estimates_cycle FOREIGN KEY(enterprise_id, cycle_id) REFERENCES subscription_capacity_cycles (enterprise_id, id),
	CONSTRAINT uq_capacity_estimates_band UNIQUE (cycle_id, threshold_percent)
) COMMENT='普通订阅四档容量估算' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

CREATE INDEX ix_access_key_issuances_expiry ON access_key_issuances (status, claim_expires_at, id);
CREATE INDEX ix_access_key_issuances_owner_status ON access_key_issuances (enterprise_id, owner_user_id, status);
CREATE INDEX ix_access_keys_owner_status ON access_keys (enterprise_id, owner_user_id, status);
CREATE INDEX ix_access_keys_prefix_status ON access_keys (key_prefix, status);
CREATE INDEX ix_access_keys_scope_status ON access_keys (enterprise_id, scope_type, status);
CREATE INDEX ix_account_health_hourly_account_bucket ON account_health_hourly (enterprise_id, provider_account_id, bucket_start);
CREATE INDEX ix_account_health_hourly_filter_bucket ON account_health_hourly (enterprise_id, filter_hash, bucket_start);
CREATE INDEX ix_account_leases_account_active ON account_leases (account_id, released_at, expires_at);
CREATE INDEX ix_account_pool_memberships_account_enabled ON account_pool_memberships (account_id, enabled);
CREATE INDEX ix_account_pools_enterprise_status ON account_pools (enterprise_id, status);
CREATE INDEX ix_quota_observation_account_fetched ON account_quota_observations (account_id, fetched_at);
CREATE INDEX ix_quota_observation_enterprise_success ON account_quota_observations (enterprise_id, success, fetched_at);
CREATE INDEX ix_account_quota_poll_states_due ON account_quota_poll_states (next_poll_at, lease_expires_at);
CREATE INDEX ix_account_quota_windows_schedulable ON account_quota_windows (enterprise_id, status, stale_at, reset_at);
CREATE INDEX ix_window_guardrails_enabled ON account_window_guardrail_policies (scope_key, account_id, enabled);
CREATE INDEX ix_account_window_reservations_account ON account_window_reservations (scope_key, account_id, window_type, status);
CREATE INDEX ix_account_window_reservations_cleanup ON account_window_reservations (status, expires_at, heartbeat_at, id);
CREATE INDEX ix_active_subject_daily_enterprise_bucket ON active_subject_daily (enterprise_id, bucket_date, subject_type);
CREATE INDEX ix_active_subject_daily_filter_bucket ON active_subject_daily (enterprise_id, filter_hash, bucket_date);
CREATE INDEX ix_aggregation_watermarks_stale ON aggregation_watermarks (enterprise_id, is_stale, data_fresh_until);
CREATE INDEX ix_approval_records_approver_id ON approval_records (approver_id);
CREATE INDEX ix_approval_records_request_id ON approval_records (request_id);
CREATE INDEX ix_approval_requests_applicant_id ON approval_requests (applicant_id);
CREATE INDEX ix_approval_requests_biz_type ON approval_requests (biz_type);
CREATE INDEX ix_approval_requests_enterprise_id ON approval_requests (enterprise_id);
CREATE INDEX ix_approval_requests_status ON approval_requests (status);
CREATE INDEX ix_approval_requests_template_id ON approval_requests (template_id);
CREATE INDEX ix_approval_template_steps_template_id ON approval_template_steps (template_id);
CREATE INDEX ix_approval_templates_biz_type ON approval_templates (biz_type);
CREATE UNIQUE INDEX ix_approval_templates_code ON approval_templates (code);
CREATE INDEX ix_approval_templates_enterprise_id ON approval_templates (enterprise_id);
CREATE INDEX ix_archive_manifests_enterprise_completed ON archive_manifests (enterprise_id, completed_at);
CREATE INDEX ix_archive_manifests_enterprise_type_time ON archive_manifests (enterprise_id, record_type, source_ended_at);
CREATE INDEX ix_audit_compliance_reports_expiry ON audit_compliance_report_jobs (status, expires_at);
CREATE INDEX ix_audit_compliance_reports_requester_created ON audit_compliance_report_jobs (requested_by, created_at);
CREATE INDEX ix_audit_compliance_reports_scope_created ON audit_compliance_report_jobs (scope_type, enterprise_id, created_at);
CREATE INDEX ix_audit_compliance_reports_status_created ON audit_compliance_report_jobs (status, created_at);
CREATE INDEX ix_audit_integrity_runs_requester_created ON audit_integrity_verification_runs (requested_by, created_at);
CREATE INDEX ix_audit_integrity_runs_scope_created ON audit_integrity_verification_runs (chain_scope, enterprise_id, created_at);
CREATE INDEX ix_audit_integrity_runs_status_created ON audit_integrity_verification_runs (status, created_at);
CREATE INDEX ix_audit_logs_action ON audit_logs (action);
CREATE INDEX ix_audit_logs_created_at ON audit_logs (created_at);
CREATE INDEX ix_audit_logs_enterprise_created ON audit_logs (enterprise_id, created_at);
CREATE INDEX ix_audit_logs_enterprise_id ON audit_logs (enterprise_id);
CREATE INDEX ix_audit_logs_is_privileged ON audit_logs (is_privileged);
CREATE INDEX ix_audit_logs_log_hash ON audit_logs (log_hash);
CREATE INDEX ix_audit_logs_trace_id ON audit_logs (trace_id);
CREATE INDEX ix_audit_logs_user_id ON audit_logs (user_id);
CREATE INDEX ix_audit_logs_archive_action ON audit_logs_archive (action);
CREATE INDEX ix_audit_logs_archive_archive_date ON audit_logs_archive (archive_date);
CREATE INDEX ix_audit_logs_archive_created_at ON audit_logs_archive (created_at);
CREATE INDEX ix_audit_logs_archive_enterprise_id ON audit_logs_archive (enterprise_id);
CREATE INDEX ix_audit_logs_archive_enterprise_tier_created ON audit_logs_archive (enterprise_id, storage_tier, created_at);
CREATE INDEX ix_audit_logs_archive_is_privileged ON audit_logs_archive (is_privileged);
CREATE INDEX ix_audit_logs_archive_log_hash ON audit_logs_archive (log_hash);
CREATE INDEX ix_audit_logs_archive_trace_id ON audit_logs_archive (trace_id);
CREATE INDEX ix_audit_logs_archive_user_id ON audit_logs_archive (user_id);
CREATE INDEX ix_audit_outbox_processed ON audit_outbox_events (processed_at, id);
CREATE INDEX ix_audit_outbox_ready ON audit_outbox_events (published_at, available_at, id);
CREATE INDEX ix_background_task_runs_cleanup ON background_task_runs (status, updated_at);
CREATE INDEX ix_brand_assets_scope_status ON brand_assets (scope_key, status);
CREATE INDEX ix_brand_assets_sha256 ON brand_assets (sha256);
CREATE INDEX ix_brand_versions_profile_status ON brand_profile_versions (profile_id, status);
CREATE INDEX ix_brand_profiles_enterprise ON brand_profiles (enterprise_id);
CREATE INDEX ix_cel_rules_enterprise_id ON cel_rules (enterprise_id);
CREATE INDEX ix_content_detection_rules_enterprise_id ON content_detection_rules (enterprise_id);
CREATE INDEX ix_review_call_enterprise_account ON content_review_calls (enterprise_id, provider_account_id, created_at);
CREATE INDEX ix_review_call_enterprise_context ON content_review_calls (enterprise_id, context_id);
CREATE INDEX ix_review_call_enterprise_created ON content_review_calls (enterprise_id, created_at);
CREATE INDEX ix_review_call_enterprise_model ON content_review_calls (enterprise_id, provider_model_id, created_at);
CREATE INDEX ix_review_call_enterprise_request ON content_review_calls (enterprise_id, request_id, stage);
CREATE INDEX ix_content_safety_policies_enterprise_id ON content_safety_policies (enterprise_id);
CREATE INDEX ix_content_safety_provider_configs_enterprise_enabled ON content_safety_provider_configs (enterprise_id, enabled);
CREATE INDEX ix_content_event_enterprise_action_created ON content_validation_events (enterprise_id, action, created_at);
CREATE INDEX ix_content_event_enterprise_created ON content_validation_events (enterprise_id, created_at);
CREATE INDEX ix_content_event_enterprise_stage_created ON content_validation_events (enterprise_id, stage, created_at);
CREATE INDEX ix_content_event_request ON content_validation_events (request_id);
CREATE INDEX ix_content_event_user_created ON content_validation_events (user_id, created_at);
CREATE INDEX ix_credential_secret_envelopes_key ON credential_secret_envelopes (key_provider, key_id);
CREATE INDEX ix_credentials_scope_domain_status ON credentials (scope_key, domain, status);
CREATE INDEX ix_delivery_tests_enterprise_created ON delivery_tests (enterprise_id, created_at);
CREATE INDEX ix_delivery_tests_rate_limit ON delivery_tests (requested_by_user_id, created_at);
CREATE INDEX ix_departments_enterprise_parent ON departments (enterprise_id, parent_department_id);
CREATE INDEX ix_departments_enterprise_status ON departments (enterprise_id, status);
CREATE INDEX ix_employee_oauth_identities_sso_config_id ON employee_oauth_identities (sso_config_id);
CREATE INDEX ix_employee_oauth_identities_user_id ON employee_oauth_identities (user_id);
CREATE INDEX ix_enterprise_alert_deliveries_retry ON enterprise_alert_deliveries (enterprise_id, status, next_attempt_at);
CREATE INDEX ix_enterprise_alert_events_open ON enterprise_alert_events (enterprise_id, status, severity, last_seen_at);
CREATE INDEX ix_enterprise_alert_events_policy ON enterprise_alert_events (enterprise_id, policy_id, last_seen_at);
CREATE INDEX ix_enterprise_alert_inbox_items_unread ON enterprise_alert_inbox_items (enterprise_id, recipient_user_id, is_read, created_at);
CREATE INDEX ix_enterprise_alert_policies_enabled ON enterprise_alert_policies (enterprise_id, enabled, scenario_code);
CREATE INDEX ix_enterprise_alert_recipients_policy ON enterprise_alert_recipients (enterprise_id, policy_id, channel_type);
CREATE INDEX ix_brand_domains_enterprise ON enterprise_brand_domains (enterprise_id, status);
CREATE INDEX ix_enterprise_fx_versions_resolution ON enterprise_fx_rate_versions (enterprise_id, from_currency, to_currency, status, effective_from, effective_to);
CREATE UNIQUE INDEX ix_enterprises_code ON enterprises (code);
CREATE INDEX ix_export_schedules_due ON export_schedules (status, next_run_at, enterprise_id);
CREATE INDEX ix_export_schedules_filter ON export_schedules (enterprise_id, filter_hash);
CREATE INDEX ix_financial_budget_periods_resolution ON financial_budget_periods (enterprise_id, scope_type, scope_key, status, period_start);
CREATE INDEX ix_gateway_requests_enterprise_status ON gateway_requests (enterprise_id, status, received_at);
CREATE INDEX ix_gateway_requests_requested_model ON gateway_requests (enterprise_id, requested_collection_id, received_at);
CREATE INDEX ix_gateway_requests_scope_received ON gateway_requests (enterprise_id, accounting_scope, department_id, project_id, received_at);
CREATE INDEX ix_gateway_requests_status_received ON gateway_requests (status, received_at);
CREATE INDEX ix_ip_whitelist_enterprise_id ON ip_whitelist (enterprise_id);
CREATE INDEX ix_ip_whitelist_whitelist_type ON ip_whitelist (whitelist_type);
CREATE INDEX ix_local_inference_model_syncs_claim ON local_inference_model_syncs (status, claim_expires_at);
CREATE INDEX ix_local_inference_model_syncs_queue ON local_inference_model_syncs (status, created_at);
CREATE INDEX ix_local_inference_network_policies_enterprise_status ON local_inference_network_policies (enterprise_id, status);
CREATE INDEX ix_masking_rules_enterprise_id ON masking_rules (enterprise_id);
CREATE INDEX ix_models_dev_import_receipts_enterprise ON models_dev_import_receipts (enterprise_id, id);
CREATE INDEX ix_notification_channels_enterprise_status ON notification_channels (enterprise_id, status, channel_type);
CREATE INDEX ix_oa_configs_enterprise_active ON oa_configs (enterprise_id, is_active);
CREATE INDEX ix_oa_offboard_logs_enterprise_id ON oa_offboard_logs (enterprise_id);
CREATE INDEX ix_operation_reason_codes_keyword ON operation_reason_codes (enterprise_id, code, name_zh_cn);
CREATE INDEX ix_operation_reason_codes_list ON operation_reason_codes (enterprise_id, scene, status, sort_order, id);
CREATE INDEX ix_outbox_events_aggregate ON outbox_events (enterprise_id, aggregate_type, aggregate_id, occurred_at);
CREATE INDEX ix_outbox_events_dispatch ON outbox_events (published_at, available_at, id);
CREATE INDEX ix_outbox_events_type_occurred ON outbox_events (enterprise_id, event_type, occurred_at);
CREATE INDEX ix_project_department_allocations_department_status ON project_department_allocations (enterprise_id, department_id, status);
CREATE INDEX ix_project_department_daily_department_bucket ON project_department_daily (enterprise_id, department_id, bucket_date);
CREATE INDEX ix_project_department_daily_project_bucket ON project_department_daily (enterprise_id, project_id, bucket_date);
CREATE INDEX ix_project_quota_closure_lines_closure ON project_quota_closure_lines (enterprise_id, closure_id);
CREATE INDEX ix_project_quota_closures_operation_reason_time ON project_quota_closures (enterprise_id, operation_reason_id, created_at);
CREATE INDEX ix_project_quota_closures_status ON project_quota_closures (enterprise_id, status, created_at);
CREATE INDEX ix_projects_enterprise_lifecycle ON projects (enterprise_id, lifecycle);
CREATE INDEX ix_projects_manager_lifecycle ON projects (enterprise_id, project_manager_id, lifecycle);
CREATE INDEX ix_provider_cost_rate_lines_version ON provider_account_cost_rate_lines (enterprise_id, cost_version_id);
CREATE INDEX ix_provider_cost_versions_resolution ON provider_account_cost_versions (enterprise_id, provider_account_id, status, effective_from, effective_to);
CREATE INDEX ix_provider_account_models_provider_account_id ON provider_account_models (provider_account_id);
CREATE INDEX ix_provider_account_models_provider_model_id ON provider_account_models (provider_model_id);
CREATE INDEX ix_provider_accounts_enterprise_manual ON provider_accounts (enterprise_id, manual_status);
CREATE INDEX ix_provider_accounts_probe_claim ON provider_accounts (probe_claim_expires_at, id);
CREATE INDEX ix_provider_accounts_provider_mode ON provider_accounts (provider_id, availability_mode);
CREATE INDEX ix_provider_attempts_account_status ON provider_attempts (account_id, status, prepared_at);
CREATE INDEX ix_provider_attempts_capacity_sample ON provider_attempts (enterprise_id, account_id, dispatch_started_at);
CREATE INDEX ix_provider_attempts_request ON provider_attempts (enterprise_id, request_id, attempt_no);
CREATE INDEX ix_provider_attempts_response ON provider_attempts (enterprise_id, upstream_response_id);
CREATE INDEX ix_provider_attempts_settlement ON provider_attempts (settlement_status, settlement_next_attempt_at, settlement_lease_until);
CREATE INDEX ix_provider_attempts_unknown_usage ON provider_attempts (status, unknown_usage_deadline_at, id);
CREATE INDEX ix_provider_configuration_drafts_enterprise_id ON provider_configuration_drafts (enterprise_id);
CREATE INDEX ix_provider_configuration_drafts_provider_id ON provider_configuration_drafts (provider_id);
CREATE INDEX ix_provider_configuration_operations_draft_id ON provider_configuration_operations (draft_id);
CREATE INDEX ix_provider_configuration_operations_enterprise_id ON provider_configuration_operations (enterprise_id);
CREATE INDEX ix_provider_credentials_provider_type ON provider_credentials (scope_key, provider_id, credential_type);
CREATE INDEX ix_provider_error_mappings_lookup ON provider_error_mappings (enterprise_id, provider_id, enabled, deleted_at);
CREATE INDEX ix_provider_models_model_name ON provider_models (model_name);
CREATE INDEX ix_provider_models_provider_id ON provider_models (provider_id);
CREATE INDEX ix_provider_quota_sources_due ON provider_quota_sources (enterprise_id, enabled, poll_enabled, provider_id);
CREATE INDEX ix_provider_statement_items_account_period ON provider_statement_items (enterprise_id, account_id, period_start, period_end);
CREATE INDEX ix_provider_statement_items_provider_observed ON provider_statement_items (enterprise_id, provider_id, observed_at);
CREATE INDEX ix_subscription_product_versions_product_status ON provider_subscription_product_versions (product_id, status, version_no);
CREATE INDEX ix_subscription_products_provider_status ON provider_subscription_products (provider_id, scope_key, status);
CREATE INDEX ix_provider_cap_policies_resolution ON provider_usage_cap_policies (enterprise_id, scope_type, scope_id, status, version_no);
CREATE INDEX ix_provider_cap_lines_policy ON provider_usage_cap_policy_lines (enterprise_id, policy_id, provider_id);
CREATE INDEX ix_provider_cap_projections_limit ON provider_usage_cap_projections (enterprise_id, access_key_id, quota_cycle_id, provider_id);
CREATE INDEX ix_provider_cap_reservations_cleanup ON provider_usage_cap_reservations (status, expires_at, id);
CREATE INDEX ix_provider_cap_reservations_cycle ON provider_usage_cap_reservations (enterprise_id, access_key_id, quota_cycle_id, provider_id, status);
CREATE INDEX ix_providers_enterprise_status ON providers (enterprise_id, status);
CREATE INDEX ix_quota_accounts_parent ON quota_accounts (enterprise_id, parent_quota_account_id);
CREATE INDEX ix_quota_accounts_scope ON quota_accounts (enterprise_id, scope_type, status);
CREATE INDEX ix_quota_assessment_exempt_cycle ON quota_assessment_exemption_allocations (enterprise_id, access_key_id, quota_cycle_id, allocation_order);
CREATE INDEX ix_quota_balance_projections_overdrawn ON quota_balance_projections (enterprise_id, overdrawn, available_quota_eq);
CREATE INDEX ix_quota_cycle_policies_due ON quota_cycle_policies (enabled, next_cycle_at, id);
CREATE INDEX ix_quota_cycle_waiting_deadline ON quota_cycle_waiting_requests (state, deadline_at, id);
CREATE INDEX ix_quota_cycle_waiting_fifo ON quota_cycle_waiting_requests (quota_cycle_id, state, sequence_no);
CREATE INDEX ix_quota_cycles_account_period ON quota_cycles (enterprise_id, quota_account_id, period_start, period_end);
CREATE INDEX ix_quota_cycles_status ON quota_cycles (status, period_end, id);
CREATE INDEX ix_quota_eq_conversion_rates_current ON quota_eq_conversion_rate_versions (source_currency, quota_eq_currency, status, effective_from, effective_to);
CREATE INDEX ix_quota_eq_model_rates_resolution ON quota_eq_model_rates (enterprise_id, catalog_id, collection_id, service_tier);
CREATE INDEX ix_quota_eq_pricing_rules_resolution ON quota_eq_pricing_rule_versions (enterprise_id, provider_id, status, effective_from, effective_to);
CREATE INDEX ix_quota_eq_rate_catalogs_resolution ON quota_eq_rate_catalogs (enterprise_id, status, effective_from, effective_to);
CREATE INDEX ix_quota_ledger_entries_replay ON quota_ledger_entries (enterprise_id, quota_account_id, id);
CREATE INDEX ix_quota_reservation_events_replay ON quota_reservation_events (enterprise_id, reservation_id, id);
CREATE INDEX ix_quota_reservations_account ON quota_reservations (enterprise_id, quota_account_id, status);
CREATE INDEX ix_quota_reservations_cleanup ON quota_reservations (status, expires_at, heartbeat_at, id);
CREATE INDEX ix_quota_transactions_account_time ON quota_transactions (enterprise_id, source_quota_account_id, occurred_at);
CREATE INDEX ix_quota_transactions_cycle ON quota_transactions (enterprise_id, quota_cycle_id, occurred_at);
CREATE INDEX ix_quota_transactions_operation_reason_time ON quota_transactions (enterprise_id, operation_reason_id, occurred_at);
CREATE INDEX ix_reconciliation_batches_account_period ON reconciliation_batches (enterprise_id, account_id, period_start, period_end);
CREATE INDEX ix_reconciliation_batches_status_started ON reconciliation_batches (enterprise_id, status, started_at);
CREATE INDEX ix_reconciliation_matches_enterprise_quality ON reconciliation_matches (enterprise_id, match_quality, matched_at);
CREATE INDEX ix_reconciliation_matches_statement_status ON reconciliation_matches (statement_item_id, status, matched_at);
CREATE INDEX ix_reconciliation_matches_usage ON reconciliation_matches (usage_record_id, matched_at);
CREATE INDEX ix_request_audit_enterprise_created ON request_audit_entries (enterprise_id, created_at);
CREATE INDEX ix_request_audit_enterprise_request ON request_audit_entries (enterprise_id, request_id);
CREATE INDEX ix_request_audit_status_created ON request_audit_entries (status, created_at);
CREATE INDEX ix_request_audit_pending ON request_audit_events (projected_at, created_at);
CREATE INDEX ix_request_audit_pending_updated ON request_audit_events (projected_at, updated_at, created_at);
CREATE INDEX ix_request_cost_projections_status ON request_cost_projections (enterprise_id, costing_status, request_id);
CREATE INDEX ix_roles_code ON roles (code);
CREATE INDEX ix_roles_enterprise_id ON roles (enterprise_id);
CREATE INDEX ix_routing_policies_match ON routing_policies (scope_key, collection_id, status, priority);
CREATE INDEX ix_sla_operation_jobs_queue ON sla_operation_jobs (status, created_at);
CREATE INDEX ix_sla_operation_jobs_scope_created ON sla_operation_jobs (enterprise_id, job_type, created_at);
CREATE INDEX ix_sso_configs_enterprise_enabled ON sso_configs (enterprise_id, enabled, priority);
CREATE INDEX ix_sticky_bindings_expiry ON sticky_bindings (expires_at);
CREATE INDEX ix_subscription_cycles_close ON subscription_billing_cycles (enterprise_id, status, period_end, late_arrival_grace_until);
CREATE INDEX ix_capacity_cycles_account ON subscription_capacity_cycles (enterprise_id, account_id, status, id);
CREATE INDEX ix_capacity_estimates_pending ON subscription_capacity_estimates (status, cycle_id);
CREATE INDEX ix_subscription_cost_periods_close ON subscription_cost_periods (enterprise_id, status, period_end, late_arrival_grace_until);
CREATE UNIQUE INDEX ix_token_blacklist_jti ON token_blacklist (jti);
CREATE INDEX ix_token_blacklist_token_family ON token_blacklist (token_family);
CREATE INDEX ix_token_blacklist_user_id ON token_blacklist (user_id);
CREATE INDEX ix_usage_cost_entries_account_time ON usage_cost_entries (enterprise_id, provider_account_id, occurred_at, id);
CREATE INDEX ix_usage_cost_entries_subscription ON usage_cost_entries (enterprise_id, subscription_cycle_id, subscription_cost_period_id, id);
CREATE INDEX ix_usage_cost_entries_usage ON usage_cost_entries (enterprise_id, usage_record_id, id);
CREATE INDEX ix_usage_cost_projections_account ON usage_cost_projections (enterprise_id, provider_account_id, costing_status);
CREATE INDEX ix_usage_cost_projections_pending ON usage_cost_projections (costing_status, updated_at, id);
CREATE INDEX ix_usage_daily_enterprise_bucket ON usage_daily (enterprise_id, bucket_date);
CREATE INDEX ix_usage_daily_filter_bucket ON usage_daily (enterprise_id, filter_hash, bucket_date);
CREATE INDEX ix_usage_hourly_enterprise_bucket ON usage_hourly (enterprise_id, bucket_start);
CREATE INDEX ix_usage_hourly_filter_bucket ON usage_hourly (enterprise_id, filter_hash, bucket_start);
CREATE INDEX ix_usage_record_archives_enterprise_tier_time ON usage_record_archives (enterprise_id, storage_tier, source_accounted_at);
CREATE INDEX ix_usage_records_archive ON usage_records (archive_tier, accounted_at, id);
CREATE INDEX ix_usage_records_enterprise_time ON usage_records (enterprise_id, accounted_at, id);
CREATE INDEX ix_usage_records_request ON usage_records (enterprise_id, request_id, accounted_at, id);
CREATE INDEX ix_usage_records_scope_time ON usage_records (enterprise_id, accounting_scope, department_id, project_id, accounted_at);
CREATE INDEX ix_usage_records_valuation_model ON usage_records (enterprise_id, valuation_model_id, accounted_at);
CREATE INDEX ix_usage_statement_lines_statement ON usage_statement_lines (enterprise_id, statement_id, line_no);
CREATE INDEX ix_usage_statements_scope_period ON usage_statements (enterprise_id, scope_type, scope_key, period_start);
CREATE INDEX ix_users_custom_role_id ON users (custom_role_id);
CREATE INDEX ix_users_department_id ON users (department_id);
CREATE INDEX ix_users_enterprise_id ON users (enterprise_id);
CREATE UNIQUE INDEX ix_users_username ON users (username);

SET FOREIGN_KEY_CHECKS = 1;

SELECT 'initial_schema installed: 131 application tables' AS status;
