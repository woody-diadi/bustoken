-- 历史结构夹具：从 5bf7338 冻结四张待退役表，仅供隔离升级回归恢复旧结构。
-- 不属于当前建库交付；只允许测试工具将 tokenplatform 重写为自有随机测试库。
USE `tokenplatform`;

-- 恢复 agent_identities 的原约束，保证测试覆盖真实历史结构。
CREATE TABLE agent_identities (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	agent_id VARCHAR(64) NOT NULL COMMENT 'Agent标识ID',
	agent_name VARCHAR(128) NOT NULL COMMENT 'Agent名称',
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	access_key_id BIGINT NOT NULL COMMENT '访问密钥ID',
	capabilities JSON NOT NULL COMMENT '能力声明(JSON)',
	max_tokens_per_request BIGINT NOT NULL COMMENT '最大Token数每请求' DEFAULT '128000',
	max_requests_per_hour INTEGER NOT NULL COMMENT '最大requests每小时' DEFAULT '1000',
	credential_hash VARCHAR(128) NOT NULL COMMENT '凭证哈希',
	hash_version VARCHAR(32) NOT NULL COMMENT '哈希算法版本',
	pepper_key_id VARCHAR(128) NOT NULL COMMENT 'Pepper密钥ID',
	expires_at DATETIME(6) NOT NULL COMMENT '过期时间',
	status VARCHAR(16) NOT NULL COMMENT '状态',
	created_by INTEGER NOT NULL COMMENT '创建人ID',
	request_count BIGINT NOT NULL COMMENT '请求次数' DEFAULT '0',
	last_used_at DATETIME(6) COMMENT '最近已用时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_agent_identities PRIMARY KEY (id),
	CONSTRAINT ck_agent_identities_status CHECK (status IN ('active','disabled','expired','revoked')),
	CONSTRAINT fk_agent_identities_access_key_id_access_keys FOREIGN KEY(access_key_id) REFERENCES access_keys (id) ON DELETE RESTRICT,
	CONSTRAINT fk_agent_identities_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE RESTRICT,
	CONSTRAINT fk_agent_identities_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id) ON DELETE CASCADE,
	UNIQUE (agent_id),
	UNIQUE (credential_hash)
) COMMENT='Agent 身份标识' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 保留历史查询索引，便于演练验证恢复结构。
CREATE INDEX ix_agent_identity_enterprise_status ON agent_identities (enterprise_id, status);

-- 恢复 credential_key_registry 的原约束，保证测试覆盖真实历史结构。
CREATE TABLE credential_key_registry (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER COMMENT '所属企业ID',
	scope VARCHAR(16) NOT NULL COMMENT '作用域：system=系统级 enterprise=企业级',
	scope_key VARCHAR(128) NOT NULL COMMENT '作用域键，如 system 或 enterprise:{id}',
	key_provider VARCHAR(32) NOT NULL COMMENT '键供应商',
	key_id VARCHAR(255) NOT NULL COMMENT '键ID',
	algorithm VARCHAR(32) NOT NULL COMMENT '算法',
	status VARCHAR(24) NOT NULL COMMENT '状态',
	activated_at DATETIME(6) COMMENT 'activated时间',
	retired_at DATETIME(6) COMMENT 'retired时间',
	last_health_at DATETIME(6) COMMENT '最近健康度时间',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_credential_key_registry PRIMARY KEY (id),
	CONSTRAINT ck_credential_key_registry_credential_key_registry_scope CHECK (scope IN ('system','enterprise')),
	CONSTRAINT ck_credential_key_registry_credential_key_registry_scope_bbea CHECK ((scope = 'system' AND enterprise_id IS NULL) OR (scope = 'enterprise' AND enterprise_id IS NOT NULL)),
	CONSTRAINT ck_credential_key_registry_credential_key_registry_status CHECK (status IN ('active_encrypt','decrypt_only','retired','unavailable')),
	CONSTRAINT fk_credential_key_registry_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT uq_credential_key_registry_key UNIQUE (scope_key, key_provider, key_id)
) COMMENT='凭证密钥注册表' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 保留历史查询索引，便于演练验证恢复结构。
CREATE INDEX ix_credential_key_registry_scope_status ON credential_key_registry (scope_key, status);

-- 恢复 reconciliation_watermarks 的原约束，保证测试覆盖真实历史结构。
CREATE TABLE reconciliation_watermarks (
	id BIGINT NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	provider_id INTEGER NOT NULL COMMENT '供应商ID',
	account_id INTEGER NOT NULL COMMENT '账户ID',
	source VARCHAR(32) NOT NULL COMMENT '来源',
	last_batch_id BIGINT COMMENT '最近批次ID',
	input_cursor VARCHAR(255) NOT NULL COMMENT '输入游标',
	matcher_rule_version VARCHAR(64) NOT NULL COMMENT 'matcher规则版本',
	watermark_at DATETIME(6) NOT NULL COMMENT '水位时间',
	data_fresh_until DATETIME(6) NOT NULL COMMENT '数据新鲜截止时间',
	is_stale BOOL NOT NULL COMMENT '是否过期/陈旧' DEFAULT '0',
	data_quality VARCHAR(16) NOT NULL COMMENT '数据质量：exact/partial/derived/manual/unknown',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_reconciliation_watermarks PRIMARY KEY (id),
	CONSTRAINT ck_reconciliation_watermarks_reconciliation_watermarks_freshness CHECK (data_fresh_until <= watermark_at),
	CONSTRAINT ck_reconciliation_watermarks_reconciliation_watermarks_quality CHECK (data_quality IN ('exact','estimated','partial','stale','unknown')),
	CONSTRAINT fk_reconciliation_watermarks_account_id_provider_accounts FOREIGN KEY(account_id) REFERENCES provider_accounts (id),
	CONSTRAINT fk_reconciliation_watermarks_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id),
	CONSTRAINT fk_reconciliation_watermarks_last_batch FOREIGN KEY(enterprise_id, last_batch_id) REFERENCES reconciliation_batches (enterprise_id, id),
	CONSTRAINT fk_reconciliation_watermarks_provider_id_providers FOREIGN KEY(provider_id) REFERENCES providers (id),
	CONSTRAINT uq_reconciliation_watermarks_enterprise_id UNIQUE (enterprise_id, id),
	CONSTRAINT uq_reconciliation_watermarks_source UNIQUE (enterprise_id, provider_id, account_id, source)
) COMMENT='对账水位线' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 保留历史查询索引，便于演练验证恢复结构。
CREATE INDEX ix_reconciliation_watermarks_stale ON reconciliation_watermarks (enterprise_id, is_stale, data_fresh_until);

-- 恢复 system_configs 的原约束，保证测试覆盖真实历史结构。
CREATE TABLE system_configs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	config_key VARCHAR(128) NOT NULL COMMENT '配置键',
	config_value VARCHAR(2048) NOT NULL COMMENT '配置值',
	value_type VARCHAR(16) NOT NULL COMMENT '值类型',
	value_sensitivity VARCHAR(16) NOT NULL COMMENT '敏感级别' DEFAULT 'non_secret',
	description TEXT COMMENT '描述',
	created_at DATETIME(6) NOT NULL COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) NOT NULL COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	version INTEGER NOT NULL COMMENT '乐观锁版本号' DEFAULT '1',
	CONSTRAINT pk_system_configs PRIMARY KEY (id),
	CONSTRAINT ck_system_configs_system_configs_non_secret_only CHECK (value_sensitivity = 'non_secret'),
	CONSTRAINT ck_system_configs_system_configs_secret_key_forbidden CHECK (LOWER(config_key) NOT REGEXP '(password|secret|token|credential|api[_-]?key|private[_-]?key)'),
	CONSTRAINT ck_system_configs_system_configs_value_type CHECK (value_type IN ('string','integer','decimal','boolean','json')),
	CONSTRAINT uq_system_configs_key UNIQUE (config_key)
) COMMENT='系统配置' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
