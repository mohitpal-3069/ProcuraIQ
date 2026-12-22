\set ON_ERROR_STOP on
BEGIN;
CREATE SCHEMA IF NOT EXISTS procuraiq;
SET LOCAL search_path TO procuraiq;
CREATE TABLE IF NOT EXISTS jnpa_nov2025 (
 report_row integer PRIMARY KEY CHECK(report_row BETWEEN 38 AND 45),
 order_id text UNIQUE NOT NULL, order_date date NOT NULL,
 supplier text NOT NULL, value_inr numeric(18,2) NOT NULL CHECK(value_inr>0)
);
CREATE TEMP TABLE source_rows (LIKE jnpa_nov2025 INCLUDING ALL) ON COMMIT DROP;
\copy source_rows FROM 'data/jnpa_nov2025.csv' CSV HEADER
INSERT INTO jnpa_nov2025 SELECT * FROM source_rows ON CONFLICT(report_row) DO UPDATE
SET order_id=excluded.order_id,order_date=excluded.order_date,
 supplier=excluded.supplier,value_inr=excluded.value_inr;
CREATE OR REPLACE VIEW awards AS
 SELECT *,extract(year from order_date-interval '3 months')::int AS fy_start
 FROM jnpa_nov2025;
CREATE OR REPLACE VIEW fiscal_summary AS
 SELECT fy_start,count(*) contracts,count(distinct supplier) suppliers,
 sum(value_inr) total_inr,round(avg(value_inr),2) average_inr,
 percentile_cont(0.5) within group(order by value_inr) median_inr
 FROM awards GROUP BY fy_start;
CREATE OR REPLACE VIEW supplier_exposure AS
 WITH totals AS (SELECT supplier,sum(value_inr) AS awarded FROM awards GROUP BY supplier)
 SELECT supplier,awarded,dense_rank() over(order by awarded desc) AS position,
 round(100*awarded/sum(awarded) over(),2) AS share_pct,
 round(100*sum(awarded) over(order by awarded desc,supplier)/sum(awarded) over(),2) AS cumulative_pct
 FROM totals;
CREATE TABLE IF NOT EXISTS demo_orders (
 order_id text PRIMARY KEY,order_date date,supplier text,item text,quantity numeric,
 unit_price numeric,status text,expected_delivery date,actual_delivery date
);
CREATE TEMP TABLE demo_input (LIKE demo_orders INCLUDING ALL) ON COMMIT DROP;
\copy demo_input FROM 'data/procurement_orders.csv' CSV HEADER
INSERT INTO demo_orders SELECT * FROM demo_input ON CONFLICT(order_id) DO NOTHING;
CREATE OR REPLACE VIEW demo_scorecard AS
 WITH orders AS (SELECT *,lower(status)='delivered' AND expected_delivery IS NOT NULL
 AND actual_delivery IS NOT NULL eligible FROM demo_orders)
 SELECT supplier,count(*) orders,sum(round(quantity*unit_price,2)) order_inr,
 count(*) FILTER (WHERE eligible) eligible_orders,
 round(100.0*count(*) FILTER(WHERE eligible AND actual_delivery<=expected_delivery)/
 nullif(count(*) FILTER(WHERE eligible),0),2) on_time_pct,
 round(avg(greatest(0,actual_delivery-expected_delivery)) FILTER(WHERE eligible),2) mean_delay
 FROM orders GROUP BY supplier;
SELECT * FROM fiscal_summary ORDER BY fy_start;
SELECT * FROM supplier_exposure ORDER BY position;
SELECT sum(order_inr),sum(eligible_orders) FROM demo_scorecard;
SELECT sum(total_inr) FROM fiscal_summary;
COMMIT;
