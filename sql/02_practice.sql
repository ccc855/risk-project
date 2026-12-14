# 第一组：基础查询与过滤

#第 1 题｜三条件筛客群：BETWEEN、AND、ORDER BY、LIMIT
#【题目】从 cust_info 中筛出“年龄在 30 到 45 岁之间（含 30 和 45）、
#月收入高于 8000 元、家属数不少于 2 人”的客户，按月收入从高到低排序，
#只取前 20 行，展示客户号、年龄、月收入、家属数。

SELECT cust_id, age, monthly_income, family_size
FROM cust_info
WHERE age BETWEEN 30 AND 45 AND monthly_income>8000 AND family_size>=2
ORDER BY  monthly_income DESC
LIMIT 20;



#第 2 题｜缺失值统计：SUM(条件) 与占比
#【题目】统计 cust_info 中月收入缺失的客户有多少个，以及这部分客户
#占总客户数的百分比，百分比保留两位小数。

SELECT COUNT(*) AS total, SUM(monthly_income IS NULL) AS income_null, 
	ROUND(SUM(monthly_income IS NULL) / COUNT(*) * 100, 2) AS null_pact
FROM cust_info;



#第 3 题｜IN 与表达式过滤：找出高使用率账户
#【题目】从 loan_acct 中找出期限为 12 个月或 24 个月、
#并且“当前负债 / 授信额度”超过 1.0 的账户，按使用率从高到低取前 20 条，
#展示账户号、客户号和保留 3 位小数的使用率。

SELECT acct_id, cust_id, ROUND(current_debt / credit_limit ,3) AS util_ratio
FROM loan_acct
WHERE term_months IN (12,24) AND current_debt / credit_limit >1.0
ORDER BY util_ratio DESC
LIMIT 20;



#第 4 题｜单客户明细：WHERE 单值过滤 + ORDER BY
#【题目】查询客户号为 11 的全部还款记录，按期号从小到大排列，
#展示期号、应还金额、实还金额、逾期天数、是否逾期。

SELECT period_no, due_amt, paid_amt, overdue_days, overdue_flag
FROM repay_rec
WHERE cust_id = 11
ORDER BY period_no;



#第二组：聚合与分组

#第 5 题｜分地区坏客户率：分组聚合的核心口径
#【题目】按地区（region）统计客户数、坏客户数（label=1）和坏客户率，
#坏客户率以百分比表示并保留两位小数，按坏客户率从高到低排序。

SELECT region, COUNT(*) AS cust_cnt, SUM(label=1) AS bad_cnt, 
	ROUND(SUM(label=1) / COUNT(*) * 100, 2) AS bad_rate_pct
FROM cust_info
GROUP BY region 
ORDER BY bad_rate_pct DESC;



#第 6 题｜HAVING：过滤分组结果而不是过滤行
#【题目】按授信期限（term_months）分组，统计账户数、平均授信额度、
#平均当前负债，只保留“平均当前负债高于 46000 元”的期限档，按期限升序排列。

SELECT term_months,COUNT(*) AS acct_cnt, 
	ROUND(AVG(credit_limit), 2) AS avg_limit,
	ROUND(AVG(current_debt), 2) AS avg_debt
FROM loan_acct
GROUP BY term_months HAVING AVG(current_debt) > 46000
ORDER BY term_months;



#第 7 题｜条件聚合：逾期天数均值为什么不能用 AVG(overdue_days)
#【题目】统计还款表的整体表现：总期数、逾期期数、逾期期次占比（百分比）、
#逾期期次的平均逾期天数、实收金额与应收金额之比（百分比）。

SELECT COUNT(*) AS periods, SUM(overdue_flag) AS overdue_periods,
	ROUND(SUM(overdue_flag) / COUNT(*) * 100, 2) AS overdue_rate_pct,
	ROUND(AVG(CASE WHEN overdue_days > 0 THEN overdue_days END), 1) AS avg_overdue_days,
	ROUND(SUM(paid_amt) / SUM(due_amt) * 100, 2) AS recovery_pct
FROM repay_rec;
	


#第 8 题｜交易维度统计：笔数、总额、均值、极值
#【题目】按交易类型（txn_type）统计各类流水的笔数、总金额、平均金额、
#单笔最大金额，按总金额从高到低排序。
select txn_type, count(*) as txn_cnt, round(sum(txn_amt), 2) as total_amt, 
	round(avg(txn_amt), 2) as avg_amt, round(max(txn_amt), 2) as max_amt
from txn_flow
group by txn_type
order by total_amt desc;



#第 9 题｜CASE WHEN 分箱：把年龄切成区间看坏账
#【题目】把客户按年龄分成“30 岁以下”“30 到 45 岁”“46 到 60 岁”“60 岁以上”四档，
#统计各档客户数和坏客户率（百分比，保留两位），按坏客户率从高到低排序。

select case
	when age<30 then '30岁以下'
	when age between 30 and 45 then '30-45岁'
	when age between 46 and 60 then '46-60岁'
	else '60岁以上'
	end as age_band,
	count(*) as cust_cnt, sum(label) as bad_cnt,
	round(sum(label) / count(*) * 100, 2) as bad_rate_pct
from cust_info
group by age_band
order by bad_rate_pct desc;



#第 10 题｜三表串联：算出客户级指标
#【题目】把客户表、账户表、还款表连接起来，算出每个客户的授信额度、
#已还总金额、逾期期数，只保留逾期期数不少于 3 期的客户，按逾期期数降序、
#已还总额降序取前 10 条。

select c.cust_id, l.credit_limit, 
round(sum(r.paid_amt), 2) as total_paid,
sum(r.overdue_flag) as overdue_periods
from cust_info c 
left join loan_acct l on c.cust_id = l.cust_id
left join repay_rec r on l.cust_id = r.cust_id
group by c.cust_id, l.credit_limit having sum(r.overdue_flag) >= 3
order by overdue_periods desc, total_paid desc
limit 10;




#第 11 题｜反连接：找出没有任何流水的客户
#【题目】找出在 txn_flow 中一条流水记录都没有的客户，
#展示客户号、地区和好坏标签。

select  c.cust_id, c.region, c.label
from cust_info c
left join txn_flow t on c.cust_id = t.cust_id
where t.txn_id is null;



#第 12 题｜一对多放大：客户数为什么要用 COUNT(DISTINCT)
#【题目】按地区统计客户数、平均每期应还金额、平均每期实还金额。

select c.region, count(distinct c.cust_id) as cust_cnt,
round(avg(r.due_amt), 2) as avg_due, 
round(avg(paid_amt), 2) as avg_paid
from cust_info c
left join repay_rec r on c.cust_id = r.cust_id
group by c.region;



#第 13 题｜再练反连接：找出没有还款记录的客户
#【题目】找出在 repay_rec 中没有任何还款记录的客户，展示客户号与地区。

select c.cust_id, c.region
from cust_info c
left join repay_rec r on c.cust_id = r.cust_id
where r.rec_id is null;



#第 14 题｜先聚合再关联：避开一对多 × 一对多的放大
#【题目】找出“消费类流水总额超过 20000 元、且逾期期数不少于 2 期”的客户，
#按消费总额降序取前 10 条，展示客户号、消费总额、逾期期数。

select c.cust_id, round(t.consum_amt, 2) as total_amt, r.od_cnt
from cust_info c
left join(
	SELECT cust_id, SUM(txn_amt) AS consum_amt 
	FROM txn_flow WHERE txn_type='消费' GROUP BY cust_id
) t on c.cust_id = t.cust_id
left join(
	SELECT cust_id, SUM(overdue_flag) AS od_cnt 
	FROM repay_rec GROUP BY cust_id
) r on c.cust_id = r.cust_id
where t.consum_amt > 20000 and r.od_cnt >= 2
order by t.consum_amt desc
limit 10;



#第四组：窗口函数

#第 15 题｜ROW_NUMBER：取每个客户最近一笔流水
#【题目】取出每个客户日期最新的一笔流水，展示客户号、交易日期、类型、
#金额、渠道，按客户号升序取前 20 行。

select cust_id, txn_date, txn_type, txn_amt, channel
from (
	select *, 
	ROW_NUMBER() OVER (PARTITION BY cust_id 
			   ORDER BY txn_date DESC, txn_id DESC) as rn
	from txn_flow
) x
where rn = 1
order by cust_id
limit 20;



#第 16 题｜三种排名函数：RANK 与 DENSE_RANK 到底差在哪
#【题目】对 loan_acct 的授信额度做全表排名，展示账户号、客户号、额度、
#RANK 名次、DENSE_RANK 名次，按额度降序取前 10 行；再单独找出
#“额度完全相同”的一组账户，对比三种函数的编号结果。

select acct_id, cust_id, credit_limit,
	rank()over (order by credit_limit desc) as rk,
	dense_rank() over (order by credit_limit desc) as drk
from loan_acct
order by credit_limit desc
limit 10;

select acct_id, credit_limit, rn, rk, drk
from(
	SELECT acct_id, credit_limit,
	ROW_NUMBER() OVER (ORDER BY credit_limit DESC) AS rn,
	RANK() OVER (ORDER BY credit_limit DESC) AS rk,
	DENSE_RANK() OVER (ORDER BY credit_limit DESC) AS drk
	FROM loan_acct
) x
where credit_limit = 720000
order by rn;



#第 17 题｜SUM OVER：逐期累计实还金额
#【题目】查询客户号 11 和 12 的逐期实还金额，并给出“到该期为止的
#累计实还金额”，按客户号和期号升序排列。

select cust_id, period_no, paid_amt, 
	round(sum(paid_amt) over (partition by cust_id
				  order by period_no), 2) as cum_paid
from repay_rec
where cust_id in (11, 12)
order by cust_id, period_no;



#第 18 题｜分组 Top N：每个地区额度前三名客户
#【题目】在每个地区内部按授信额度从高到低取前三名客户，展示地区、
#客户号、授信额度、地区内排名。

select region, cust_id, credit_limit, rn
from (
	select c.region, c.cust_id, l.credit_limit,
	row_number() over (partition by c.region
			   order by l.credit_limit desc) as rn
	from cust_info c left join loan_acct l on c.cust_id = l.cust_id
) x
where rn <= 3
order by region;



#第 19 题｜LAG：取上一期逾期天数并算差值
#【题目】查询客户号 11 的逐期逾期天数，同时取出“上一期”的逾期天数，
#并算出两期之间的差值。

select cust_id, period_no, overdue_days,
	lag(overdue_days) over (partition by cust_id
				order by period_no) as prev_days,
	overdue_days - lag(overdue_days) over (partition by cust_id
						order by period_no) as days_gap
from repay_rec
where cust_id = 11
order by period_no;
