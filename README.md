# ProcuraIQ · Procurement analytics

[Open the live public dashboard](https://procuraiq.streamlit.app/) · Public records and synthetic demo only

## MySQL 8 analytics

From the repository root connect to a trusted local MySQL 8 server with `mysql --local-infile=1 --default-character-set=utf8mb4 -u YOUR_USER -p`. Run `SOURCE run_mysql.sql` at the mysql prompt. The server must allow local imports (check `SHOW VARIABLES LIKE 'local_infile';`). The script creates **procuraiq**. Use a fresh schema name for a second import. It does not drop existing data. Stop on any import errors.

The MySQL views separate real JNPA awards from synthetic delivery performance. The dashboard can still run independently of the database.

Compare public contract values, measure supplier concentration, and monitor fulfillment in a private order export. The app keeps public awards separate from delivery performance.

![Indian contract dashboard](screenshots/india.png)

[Business findings](docs/findings.md) · [MySQL analysis](sql/procurement.sql) · [Indian source extract](data/jnpa_nov2025.csv)

## India and currency

Choose **India · JNPA contracts** for eight contracts published by the [Jawaharlal Nehru Port Authority](https://www.jnport.gov.in/uploads/content_manager/PPD_Department.pdf#page=5). This is a fixed extract of PPD records 38–45 in the November 2025 report. Contract dates and values were transcribed in INR. Vendor prefixes and spacing were normalized. The report URL may be reused by the publisher. These records are a selected set of ongoing or concluded contracts. They cannot establish total procurement, delivery punctuality or a recurring monthly trend.

Select **Austin public orders** and choose USD or INR. [Frankfurter](https://api.frankfurter.dev/v1/latest?base=USD&symbols=INR) supplies the dated reference rate. The dashboard checks the cached quote on refresh with a one-hour cache lifetime. A quote older than five days produces a warning. If retrieval fails, use USD. All converted amounts use the same current reference rate, including past months. They are comparison values, not historical FX accounting. The export retains original USD, quote date and rate. Orders are rounded individually to paise. Monthly planning converts aggregate values.

The financial-year selector uses April through March for all sources. For US awards this is an analytical grouping. Filters affect the order dashboard only. The **Spend & risk** tab calculates the largest supplier share, top-five concentration, mean order value and financial-year totals. Delivery-enabled sources also show on-time percentage, missing dates, average nonnegative delay days, overdue counts and open value. A missing rate means zero eligible observations.

## MySQL and deployment



Run `docker build -t procuraiq .` then `docker run --rm -p 127.0.0.1:8501:8501 procuraiq` for a local container. No private company feed should be enabled on a public instance. The included CI workflow runs offline tests. Historical prototype screenshots and planning notes predate these changes.

## Run locally

Use Python 3.12 from the repository root in a virtual environment.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

The root app.py launches the same dashboard. Run `python -m unittest -v` to check calculations, validation, CSV export and file refresh without network access.

## Choose a source

- **Austin public orders** reads the [City of Austin goods procurement dataset](https://data.austintexas.gov/d/3ebq-e9iz) over HTTPS. The city publishes weekly. The dashboard groups lines by order, supplier and award date, sums published item amounts in USD and retrieves the latest 500 orders. Quantity and price can be zero on priced lines. Sample commodity is the alphabetically first description. No fulfillment data is provided. Filters narrow this window and totals apply only to the selection.
- **Company feed** appears when PROCURA_CSV is set. Use an absolute path to a regularly replaced file or a direct HTTPS URL returning a full CSV snapshot. Optional PROCURA_TOKEN supplies a bearer token for HTTPS. Redirects are disabled. Set environment variables before starting Streamlit. If configured, this is the default source.
- **Upload CSV** reads a single snapshot in the current session.
- **Synthetic demo** uses [20 sample orders](data/procurement_orders.csv) worth ₹258,175. Seven are open and five arrived late. Eight of thirteen eligible deliveries arrived on time.

Public and company sources are checked every minute while the dashboard is open with automatic refresh enabled. Refresh now bypasses the session’s 55-second cache. A check confirms retrieval only. Data freshness depends on the publisher. Failed loads display an error. No credentials or company records are included.

## Company setup on Windows

```powershell
$env:PROCURA_CSV = 'C:\Procurement\orders.csv'
python -m streamlit run app.py --server.address 127.0.0.1
```

Replace the example path with your export. Use an access-controlled host for private data. This app has no login and every visitor can view and download the configured feed. Keep data and credentials outside Git.

Provide one row per unique order ID in UTF-8 with these headers.

```csv
order_id,order_date,supplier,item,quantity,unit_price,status,expected_delivery,actual_delivery
```

Use YYYY-MM-DD dates. Delivery dates can be blank. Supply nonnegative decimal quantities and INR prices without separators. Value includes all statuses and rounds each line to paise. Delivered, closed and cancelled (or canceled) are excluded from open orders. All other statuses are open. Overdue means open past the expected date in India. Only delivered orders with both delivery dates contribute to the on-time percentage. Receipt on the due date counts as on time. Missing dates are flagged for review.

Use the attention checkbox to isolate open, late and incomplete deliveries. Download exports visible orders with spreadsheet formula prefixes escaped. Historical screenshots and planning documents describe the original prototype.

## Monthly planning

Select **Austin public orders → Monthly planning** for a one-month estimate of total award value in USD. This view queries citywide monthly aggregates independently of the 500-order list. Refresh history clears the hourly cache. For company or uploaded INR orders, provide complete history including at least 12 closed months after the first export month. All statuses count. The small demo deliberately shows no forecast.

The estimate covers the entire current month, excluding partial current-month data. Up to 24 consecutive closed months are used. Gaps block calculation. Each month after the first three is estimated twice using only preceding totals. The previous month and trailing three-month average compete on mean absolute error (MAE), with ties going to the previous month. RMSE highlights large misses. Download the comparison to inspect individual errors.

Results describe order commitments, not cash paid. Backtest errors are for method selection, not independent validation. Large orders, corrections and delayed reporting can materially change estimates. The warning at MAE of 25% of the estimate is a planning heuristic, not a confidence interval.

## Public hosting

Use app/app.py or public_app.py on the main branch for Streamlit Community Cloud. It opens the JNPA snapshot and offers Austin public orders and the synthetic example. Company feeds and uploads are disabled. No secrets are required. Reserve app.py for private installations.
