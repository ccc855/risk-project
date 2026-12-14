#1.建表 2.落库 3.校验

#先删旧表：保证脚本能重复执行，不会报“表已存在”
#只删feature_wide这张自己建的表，四张底表不受影响

DROP TABLE IF EXISTS feature_wide;

CREATE TABLE feature_wide(
	cust_id BIGINT NOT NULL COMMENT '客户编号，主键，保证一客户一行',
	od_cnt INT NULL COMMENT '累计逾期期次：近12期中逾期几期',
	first_od_month INT NULL COMMENT '首次逾期距基准日月数；从未逾期为NULL',
	max_consecutive_od INT NULL COMMENT '最大连续逾期期数',
	od_amt_ratio DECIMAL(10,4) NULL COMMENT '逾期未收金额占比=未收/应还总额',
	od_flag_3m TINYINT NULL COMMENT '近三个月是否发生逾期 1是 0否',
	
	credit_limit DECIMAL(12,2) NULL COMMENT '授信额度，元',
	current_debt DECIMAL(12,2) NULL COMMENT '当前负债，元',
	util_rate DECIMAL(10,4) NULL COMMENT '额度使用率=当前负债/授信额度',
	dti DECIMAL(10,4) NULL COMMENT '负债收入比=负债/（月收入*12）',
	acct_age_months INT NULL COMMENT '账龄（月）=基准日-开户日',
	
	txn_cnt_3m INT NULL COMMENT '近三个月交易笔数',
	txn_amt_3m DECIMAL(14,2) NULL COMMENT '近三个月交易金额合计',
	txn_amt_std DECIMAL(14,2) NULL COMMENT '近三个月单笔金额标准差',
	days_since_last_txn INT NULL COMMENT '最近一次交易距基准日天数',
	txn_cnt_per_month DECIMAL(10,2) NULL COMMENT '月均交易笔数=近三个月笔数/3',
	
	age TINYINT NULL COMMENT '年龄',
	monthly_income DECIMAL(12,2) NULL COMMENT ' 月收入，允许NULL',
	family_size TINYINT NULL COMMENT '家庭人数',
	region VARCHAR(16) NULL COMMENT '地区，模拟字段',
	income_bin VARCHAR(16) NULL COMMENT '收入分箱，含“缺失”一档',
	
	label TINYINT NULL COMMENT '标签：1=两年内出现90天以上逾期',
	obs_date DATE NULL COMMENT '观测基准日，写入表内用于复现追溯',
	
	PRIMARY KEY (cust_id)
)ENGINE=INNODB DEFAULT CHARSET=utf8mb4 COMMENT='特征宽表：一客户一行，供阶段四建模取数';	


#观测基准日，写死基准日，之后每次结果可复现
SET @obs = DATE '2026-11-26';

#列写全，顺序不能错
INSERT INTO feature_wide(
	cust_id, od_cnt, first_od_month, max_consecutive_od, od_amt_ratio, od_flag_3m,
	credit_limit, current_debt, util_rate, dti, acct_age_months,
	txn_cnt_3m, txn_amt_3m, txn_amt_std, days_since_last_txn, txn_cnt_per_month,
	age, monthly_income, family_size, region, income_bin, label, obs_date
)

WITH
#还款汇总：每户一行，负责od_cnt/fisrt_od_month/od_amt_ratio/od_flag_3m
repay_agg AS (
	SELECT r.cust_id,
	
		#每个客户逾期几次
		SUM(r.overdue_flag) AS od_cnt,
		
		#第一次逾期到基准日的月数
		TIMESTAMPDIFF(MONTH,
			MIN(CASE WHEN r.overdue_flag = 1 THEN r.due_date END),
			@obs) AS first_od_month,
			
		#每期未收金额=应还-实还，和0比取最大值，是防止出现负数
		SUM(GREATEST(r.due_amt - r.paid_amt, 0)) AS unpaid_amt,
		
		#应还总额
		SUM(r.due_amt) AS due_total,
		
		#只在“基准日前三个月”这个窗口里取标记，窗口外给NULL（被max跳过）
		MAX(CASE WHEN r.due_date >= @obs - INTERVAL 3 MONTH
			AND r.due_date <= @obs
			THEN r.overdue_flag END) AS od_flag_3m
	FROM repay_rec r
	GROUP BY r.cust_id
),

#期号排序：给每户每期打两个序号，为“连续”做准备
od_seq AS (
	SELECT r.cust_id, r.period_no, r.overdue_flag,
		#户内按账期升序排，1，2，3...
		ROW_NUMBER() OVER (PARTITION BY cust_id ORDER BY r.period_no) AS rn,
		#户内再按“逾期/未逾期”分组各排各的
		ROW_NUMBER() OVER (PARTITION BY r.cust_id, r.overdue_flag ORDER BY r.period_no) AS rn_flag
	FROM repay_rec r
),

#差值分组：同一段连续的同类记录，两个序号之差恒定
od_island AS (
	#连续逾期的那几期会算出同一个island值，中间断一期，值就变
	SELECT cust_id, overdue_flag, rn - rn_flag AS island
	FROM od_seq
),

#每段连续逾期有多长
od_run AS (
	SELECT cust_id, COUNT(*) AS run_len
	FROM od_island
	WHERE overdue_flag = 1 #只看逾期段
	GROUP BY cust_id, island #段内计数
),

#每户取最长的那一段
od_max AS (
	SELECT cust_id, MAX(run_len) AS max_consecutive_od
	FROM od_run
	GROUP BY cust_id
),

#流水汇总：近三个月笔数/金额/标准差+最近一次交易日期
txn_agg AS (
	SELECT t.cust_id,
		#case给null的行不被count计入，这就是条件计数
		COUNT(CASE WHEN t.txn_date >= @obs - INTERVAL 3 MONTH
			AND t.txn_date <= @obs THEN 1 END) AS txn_cnt_3m,
		SUM(CASE WHEN t.txn_date >= @obs - INTERVAL 3 MONTH
                     AND t.txn_date <= @obs THEN t.txn_amt END) AS txn_amt_3m,
                #STDDEV_SAMP是样本标准差（除以n-1），只有1笔时返回NULL
                STDDEV_SAMP(CASE WHEN t.txn_date >= @obs - INTERVAL 3 MONTH
			    AND t.txn_date <= @obs THEN t.txn_amt END) AS txn_amt_std,
		MAX(t.txn_date) AS last_txn_date
	FROM txn_flow t
	GROUP BY t.cust_id
)

#拼宽表：主表是客户表，其余全部LEFT JOIN
SELECT c.cust_id,
	#coalesce(a,b,c,...)表示依次找括号内第一个不为NULL的东西输出
	#外连接如果od_cnt值为NULL，就在合并之后的总表里填0
	COALESCE(r.od_cnt, 0) AS od_cnt,
	r.first_od_month,
	COALESCE(m.max_consecutive_od, 0) AS max_consecutive_od,
	#NULLIF(分母,0)：分母为0时返回NULL，避免除零
	ROUND(r.unpaid_amt / NULLIF(r.due_total, 0), 4) AS od_amt_ratio,
	COALESCE(r.od_flag_3m, 0) AS od_flag_3m,
	a.credit_limit,
	a.current_debt,
	ROUND(a.current_debt / NULLIF(a.credit_limit, 0), 4) AS util_rate,
	ROUND(a.current_debt / NULLIF(c.monthly_income * 12, 0), 4) AS dti,
	TIMESTAMPDIFF(MONTH, a.open_date, @obs) AS acct_age_months,
	COALESCE(t.txn_cnt_3m, 0) AS txn_cnt_3m,
	COALESCE(t.txn_amt_3m, 0) AS txn_amt_3m,
	COALESCE(t.txn_amt_std, 0) AS txn_amt_std,
	DATEDIFF(@obs, t.last_txn_date) AS days_since_last_txn,
	COALESCE(t.txn_cnt_3m, 0) / 3.0 AS txn_cnt_per_month,
	c.age, c.monthly_income, c.family_size, c.region,
	CASE 
		WHEN c.monthly_income IS NULL THEN '缺失'
		WHEN c.monthly_income < 3000 THEN '3000以下'
		WHEN c.monthly_income < 6000 THEN '3000-6000'
		WHEN c.monthly_income <10000 THEN '6000-10000'
		ELSE '10000以上'
	END AS income_bin,
	c.label,
	@obs AS obs_date
FROM cust_info c
JOIN loan_acct a ON a.cust_id = c.cust_id
LEFT JOIN repay_agg r ON r.cust_id = c.cust_id
LEFT JOIN od_max m ON m.cust_id = c.cust_id
LEFT JOIN txn_agg t ON t.cust_id = c.cust_id

	

	
	
			    