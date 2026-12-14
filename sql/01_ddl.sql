-- =============================================================
-- 01_ddl.sql 风控数据链路项目：建库与四张业务表 DDL
-- 数据库：risk_project
-- 说明：cust_info / loan_acct / repay_rec / txn_flow
--       cust_info.label 与 repay_rec.overdue_flag 为补充字段
-- =============================================================

CREATE DATABASE IF NOT EXISTS risk_project
  DEFAULT CHARACTER SET utf8mb4
  COLLATE utf8mb4_0900_ai_ci;

USE risk_project;

-- 客户基础信息表
CREATE TABLE IF NOT EXISTS cust_info (
  cust_id        BIGINT         NOT NULL COMMENT '客户编号',
  age            TINYINT UNSIGNED NULL COMMENT '年龄',
  monthly_income DECIMAL(12,2) NULL COMMENT '月收入（源数据 MonthlyIncome，允许缺失）',
  family_size    TINYINT UNSIGNED NULL COMMENT '家庭受抚养人数（源数据 NumberOfDependents）',
  region         VARCHAR(16)    NULL COMMENT '地区（脚本按 cust_id 哈希生成，模拟数据）',
  label          TINYINT        NULL COMMENT '逾期标签 1=是 0=否（源数据 SeriousDlqin2yrs）',
  PRIMARY KEY (cust_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='客户基础信息';

-- 授信账户表
CREATE TABLE IF NOT EXISTS loan_acct (
  acct_id      BIGINT         NOT NULL COMMENT '账户编号',
  cust_id      BIGINT         NOT NULL COMMENT '客户编号',
  credit_limit DECIMAL(12,2) NULL COMMENT '授信额度',
  current_debt DECIMAL(12,2) NULL COMMENT '当前负债',
  open_date    DATE           NULL COMMENT '开户日期',
  term_months  TINYINT UNSIGNED NULL COMMENT '贷款期限（月）',
  PRIMARY KEY (acct_id),
  KEY idx_loan_cust (cust_id),
  CONSTRAINT fk_loan_cust FOREIGN KEY (cust_id) REFERENCES cust_info (cust_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='授信账户';

-- 还款记录表
CREATE TABLE IF NOT EXISTS repay_rec (
  rec_id        BIGINT         NOT NULL COMMENT '还款记录编号',
  cust_id       BIGINT         NOT NULL COMMENT '客户编号',
  period_no    TINYINT UNSIGNED NOT NULL COMMENT '账期序号，从 1 开始',
  due_amt       DECIMAL(12,2) NULL COMMENT '本期应还金额',
  paid_amt      DECIMAL(12,2) NULL COMMENT '本期实还金额',
  overdue_days  INT            NOT NULL DEFAULT 0 COMMENT '逾期天数，0=未逾期',
  due_date      DATE           NULL COMMENT '到期日',
  overdue_flag  TINYINT        NOT NULL DEFAULT 0 COMMENT '逾期标记 1=逾期 0=未逾期（由 overdue_days>0 派生）',
  PRIMARY KEY (rec_id),
  KEY idx_repay_cust (cust_id),
  CONSTRAINT fk_repay_cust FOREIGN KEY (cust_id) REFERENCES cust_info (cust_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='还款记录';

-- 交易流水表（模拟数据）
CREATE TABLE IF NOT EXISTS txn_flow (
  txn_id    BIGINT         NOT NULL COMMENT '流水编号',
  cust_id   BIGINT         NOT NULL COMMENT '客户编号',
  txn_date  DATE           NULL COMMENT '交易日期',
  txn_amt   DECIMAL(12,2) NULL COMMENT '交易金额',
  txn_type  VARCHAR(16)    NULL COMMENT '交易类型：消费/还款/转账/提现',
  channel   VARCHAR(16)    NULL COMMENT '交易渠道：APP/网银/线下/快捷支付',
  PRIMARY KEY (txn_id),
  KEY idx_txn_cust (cust_id),
  CONSTRAINT fk_txn_cust FOREIGN KEY (cust_id) REFERENCES cust_info (cust_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='交易流水（脚本模拟生成）';
