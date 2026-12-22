-- Historical empty tables from commit 0dd957e; used only by isolated cleanup-upgrade tests.
-- Current full installs must not create these tables.
SET NAMES utf8mb4;
USE `tokenplatform`;

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE TABLE global_rules (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	name VARCHAR(128) NOT NULL COMMENT '规则名称',
	rule_type VARCHAR(64) NOT NULL COMMENT '规则类型：content_filter=内容过滤 model_restriction=模型限制 rate_limit=频率限制 ip_whitelist=IP白名单',
	rule_config JSON COMMENT '规则配置(JSON)',
	priority INTEGER COMMENT '优先级',
	description TEXT COMMENT '描述',
	enterprise_id INTEGER COMMENT '所属企业ID',
	is_active BOOL NOT NULL COMMENT '是否启用',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	deleted_at DATETIME(6) COMMENT '软删除时间(NULL表示未删除)',
	CONSTRAINT pk_global_rules PRIMARY KEY (id),
	CONSTRAINT fk_global_rules_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id)
) COMMENT='全局规则' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_global_rules_enterprise_id ON global_rules (enterprise_id);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_global_rules_rule_type ON global_rules (rule_type);

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE TABLE masking_rule_files (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	enterprise_id INTEGER NOT NULL COMMENT '所属企业ID',
	file_name VARCHAR(200) NOT NULL COMMENT '文件名',
	file_path VARCHAR(500) NOT NULL COMMENT '文件路径',
	file_type VARCHAR(16) NOT NULL COMMENT '文件类型：upload/server',
	file_hash VARCHAR(64) COMMENT '文件哈希',
	file_size INTEGER COMMENT '文件大小',
	rule_count INTEGER COMMENT '规则数量',
	status VARCHAR(16) COMMENT '状态：pending/active/error',
	error_msg TEXT COMMENT '错误信息',
	last_sync_at DATETIME(6) COMMENT '最近同步时间',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	updated_at DATETIME(6) COMMENT '更新时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_masking_rule_files PRIMARY KEY (id),
	CONSTRAINT fk_masking_rule_files_enterprise_id_enterprises FOREIGN KEY(enterprise_id) REFERENCES enterprises (id)
) COMMENT='脱敏规则文件' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_masking_rule_files_enterprise_id ON masking_rule_files (enterprise_id);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_masking_rule_files_file_hash ON masking_rule_files (file_hash);

-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE TABLE rate_limit_logs (
	id INTEGER NOT NULL COMMENT '主键ID' AUTO_INCREMENT,
	user_id INTEGER NOT NULL COMMENT '用户ID',
	enterprise_id INTEGER COMMENT '企业ID',
	ip_address VARCHAR(64) COMMENT '请求IP',
	created_at DATETIME(6) COMMENT '创建时间' DEFAULT CURRENT_TIMESTAMP(6),
	CONSTRAINT pk_rate_limit_logs PRIMARY KEY (id)
) COMMENT='速率限制请求日志表 - 记录API请求时间戳用于滑动窗口计数' ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX idx_ip_created ON rate_limit_logs (ip_address, created_at);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX idx_user_enterprise_created ON rate_limit_logs (user_id, enterprise_id, created_at);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_rate_limit_logs_created_at ON rate_limit_logs (created_at);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_rate_limit_logs_ip_address ON rate_limit_logs (ip_address);
-- 处理当前数据库语句，保持迁移顺序、幂等性和失败语义。
CREATE INDEX ix_rate_limit_logs_user_id ON rate_limit_logs (user_id);
