CREATE VIEW awards AS SELECT *,YEAR(DATE_SUB(order_date,INTERVAL 3 MONTH)) fy_start FROM jnpa_nov2025;
CREATE VIEW fiscal_summary AS
WITH r AS (SELECT *,ROW_NUMBER() OVER(PARTITION BY fy_start ORDER BY value_inr) i,COUNT(*) OVER(PARTITION BY fy_start) n FROM awards)
SELECT fy_start,count(*) contracts,count(distinct supplier) suppliers,sum(value_inr) total_inr,
 ROUND(AVG(value_inr),2) average_inr,AVG(IF(i IN (FLOOR((n+1)/2),FLOOR((n+2)/2)),value_inr,NULL)) median_inr
FROM r GROUP BY fy_start;
CREATE VIEW supplier_exposure AS
WITH totals AS (SELECT supplier,SUM(value_inr) awarded FROM awards GROUP BY supplier)
SELECT supplier,awarded,DENSE_RANK() OVER(ORDER BY awarded DESC) supplier_rank,
 ROUND(100*awarded/SUM(awarded) OVER(),2) share_pct,
 ROUND(100*SUM(awarded) OVER(ORDER BY awarded DESC,supplier)/SUM(awarded) OVER(),2) cumulative_pct FROM totals;
CREATE VIEW demo_scorecard AS
WITH orders AS (SELECT *,LOWER(status)='delivered' AND expected_delivery IS NOT NULL AND actual_delivery IS NOT NULL eligible FROM demo_orders)
SELECT supplier,COUNT(*) orders,SUM(ROUND(quantity*unit_price,2)) order_inr,SUM(eligible) eligible_orders,
 ROUND(100*SUM(IF(eligible,actual_delivery<=expected_delivery,0))/NULLIF(SUM(eligible),0),2) on_time_pct,
 ROUND(AVG(IF(eligible,GREATEST(0,DATEDIFF(actual_delivery,expected_delivery)),NULL)),2) mean_delay
FROM orders GROUP BY supplier;
SELECT * FROM fiscal_summary ORDER BY fy_start;
SELECT * FROM supplier_exposure ORDER BY supplier_rank;
SELECT SUM(order_inr),SUM(eligible_orders) FROM demo_scorecard;
SELECT SUM(total_inr) FROM fiscal_summary;
