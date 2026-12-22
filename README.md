# ProcuraIQ

Explore public purchase awards or monitor delivery performance from your own order export.

## Run locally

Use Python 3.12 from the repository root in a virtual environment.

```sh
python -m pip install -r requirements.txt
python -m streamlit run app/app.py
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
python -m streamlit run app/app.py --server.address 127.0.0.1
```

Replace the example path with your export. Use an access-controlled host for private data. This app has no login and every visitor can view and download the configured feed. Keep data and credentials outside Git.

Provide one row per unique order ID in UTF-8 with these headers.

```csv
order_id,order_date,supplier,item,quantity,unit_price,status,expected_delivery,actual_delivery
```

Use YYYY-MM-DD dates. Delivery dates can be blank. Supply nonnegative decimal quantities and INR prices without separators. Value includes all statuses and rounds each line to paise. Delivered, closed and cancelled (or canceled) are excluded from open orders. All other statuses are open. Overdue means open past the expected date in India. Only delivered orders with both delivery dates contribute to the on-time percentage. Receipt on the due date counts as on time. Missing dates are flagged for review.

Use the attention checkbox to isolate open, late and incomplete deliveries. Download exports visible orders with spreadsheet formula prefixes escaped. Historical screenshots and planning documents describe the original prototype.
