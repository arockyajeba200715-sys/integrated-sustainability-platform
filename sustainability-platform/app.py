from flask import Flask, render_template, request, redirect, url_for, flash, Response
import sqlite3
import csv
import hashlib
import random
from io import TextIOWrapper
from pathlib import Path
from datetime import date, timedelta

app = Flask(__name__)
app.secret_key = "change-this-secret-key"
DB_PATH = Path(__file__).with_name("sustainability.db")

# DEMONSTRATION VALUES ONLY. Replace these with suitable, cited factors for
# your country, reporting period, and activity before using real data.
EMISSION_FACTORS = {
    "electricity": {"factor": 0.70, "unit": "kg CO2e/kWh", "activity_unit": "kWh"},
    "fuel": {"factor": 2.31, "unit": "kg CO2e/litre", "activity_unit": "litre"},
    "waste": {"factor": 0.50, "unit": "kg CO2e/kg", "activity_unit": "kg"},
}

def connect_db():
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection

def init_db():
    with connect_db() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS activity_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization TEXT NOT NULL,
                record_date TEXT NOT NULL,
                electricity_kwh REAL NOT NULL DEFAULT 0,
                fuel_litres REAL NOT NULL DEFAULT 0,
                waste_kg REAL NOT NULL DEFAULT 0,
                electricity_emissions REAL NOT NULL DEFAULT 0,
                fuel_emissions REAL NOT NULL DEFAULT 0,
                waste_emissions REAL NOT NULL DEFAULT 0,
                total_emissions REAL NOT NULL DEFAULT 0,
                record_source TEXT NOT NULL DEFAULT 'manual',
                import_key TEXT
            )
        """)
        # Safe migrations for databases created by the earlier version.
        columns = {row[1] for row in db.execute("PRAGMA table_info(activity_records)").fetchall()}
        if "record_source" not in columns:
            db.execute("ALTER TABLE activity_records ADD COLUMN record_source TEXT NOT NULL DEFAULT 'manual'")
        if "import_key" not in columns:
            db.execute("ALTER TABLE activity_records ADD COLUMN import_key TEXT")
        db.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_activity_import_key ON activity_records(import_key) WHERE import_key IS NOT NULL")
        db.execute("""
            CREATE TABLE IF NOT EXISTS reduction_targets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization TEXT NOT NULL,
                baseline_month TEXT NOT NULL,
                target_percent REAL NOT NULL CHECK(target_percent > 0 AND target_percent <= 100),
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                UNIQUE(organization, baseline_month)
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS esg_records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                organization TEXT NOT NULL,
                record_date TEXT NOT NULL,
                environmental_score REAL NOT NULL,
                social_score REAL NOT NULL,
                governance_score REAL NOT NULL,
                overall_score REAL NOT NULL
            )
        """)

def calculate_emissions(electricity, fuel, waste):
    electricity_emissions = electricity * EMISSION_FACTORS["electricity"]["factor"]
    fuel_emissions = fuel * EMISSION_FACTORS["fuel"]["factor"]
    waste_emissions = waste * EMISSION_FACTORS["waste"]["factor"]
    return electricity_emissions, fuel_emissions, waste_emissions, electricity_emissions + fuel_emissions + waste_emissions


def load_synthetic_sample_data():
    """Insert 500 clearly labelled fictional rows once; stable keys prevent duplicates."""
    rng = random.Random(20261011)
    organizations = ["Synthetic Campus A", "Synthetic Campus B", "Synthetic Office C", "Synthetic Factory D", "Synthetic Hotel E"]
    start = date(2025, 1, 1)
    with connect_db() as db:
        already_loaded = db.execute("SELECT 1 FROM activity_records WHERE record_source = 'synthetic_sample' LIMIT 1").fetchone()
        if already_loaded:
            return 0
        rows = []
        for i in range(500):
            org = organizations[i % len(organizations)]
            day = start + timedelta(days=rng.randrange(0, 630))
            electricity = round(rng.uniform(250, 2200), 2)
            fuel = round(rng.uniform(10, 260), 2)
            waste = round(rng.uniform(5, 140), 2)
            ee, fe, we, total = calculate_emissions(electricity, fuel, waste)
            key = f"synthetic-sample-v1-{i+1:04d}"
            rows.append((org, day.isoformat(), electricity, fuel, waste, ee, fe, we, total, "synthetic_sample", key))
        db.executemany("""INSERT OR IGNORE INTO activity_records
            (organization, record_date, electricity_kwh, fuel_litres, waste_kg,
             electricity_emissions, fuel_emissions, waste_emissions, total_emissions, record_source, import_key)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
        return len(rows)


def parse_nonnegative(row, field, line_number):
    raw = (row.get(field) or "").strip()
    try:
        value = float(raw)
    except (TypeError, ValueError):
        raise ValueError(f"Row {line_number}: '{field}' must be a number.")
    if value < 0:
        raise ValueError(f"Row {line_number}: '{field}' cannot be negative.")
    return value


def number_from_form(field_name):
    value = request.form.get(field_name, "").strip()
    if not value:
        return 0.0
    try:
        number = float(value)
    except ValueError:
        raise ValueError(f"{field_name.replace('_', ' ').title()} must be a number.")
    if number < 0:
        raise ValueError(f"{field_name.replace('_', ' ').title()} cannot be negative.")
    return number

@app.route("/")
def index():
    with connect_db() as db:
        records = db.execute(
            "SELECT * FROM activity_records ORDER BY record_date DESC, id DESC"
        ).fetchall()
        latest_esg = db.execute(
            "SELECT * FROM esg_records ORDER BY record_date DESC, id DESC LIMIT 1"
        ).fetchone()
        totals = db.execute("""
            SELECT
                COALESCE(SUM(electricity_emissions), 0) AS electricity,
                COALESCE(SUM(fuel_emissions), 0) AS fuel,
                COALESCE(SUM(waste_emissions), 0) AS waste,
                COALESCE(SUM(total_emissions), 0) AS total,
                COUNT(*) AS record_count
            FROM activity_records
        """).fetchone()

    chart_data = {
        "labels": ["Electricity", "Fuel", "Waste"],
        "values": [
            round(totals["electricity"], 2),
            round(totals["fuel"], 2),
            round(totals["waste"], 2),
        ],
    }
    # Monthly trends default to user-entered and CSV-uploaded data.
    # Synthetic sample rows are available through a chart toggle, but are
    # not mixed into the default trend because they are fictional.
    monthly_real = {}
    monthly_all = {}
    for row in records:
        month = row["record_date"][:7]
        monthly_all[month] = monthly_all.get(month, 0) + row["total_emissions"]
        if row["record_source"] != "synthetic_sample":
            monthly_real[month] = monthly_real.get(month, 0) + row["total_emissions"]
    monthly_real_labels = sorted(monthly_real.keys())
    monthly_real_values = [round(monthly_real[m], 2) for m in monthly_real_labels]
    monthly_all_labels = sorted(monthly_all.keys())
    monthly_all_values = [round(monthly_all[m], 2) for m in monthly_all_labels]

    with connect_db() as db:
        targets = db.execute("SELECT * FROM reduction_targets ORDER BY organization, baseline_month").fetchall()
        target_results = []
        for target in targets:
            baseline_row = db.execute("""
                SELECT COALESCE(SUM(total_emissions), 0) AS total
                FROM activity_records
                WHERE organization = ? AND substr(record_date, 1, 7) = ?
                  AND record_source != 'synthetic_sample'
            """, (target["organization"], target["baseline_month"])).fetchone()
            current_row = db.execute("""
                SELECT substr(record_date, 1, 7) AS month, SUM(total_emissions) AS total
                FROM activity_records
                WHERE organization = ? AND substr(record_date, 1, 7) > ?
                  AND record_source != 'synthetic_sample'
                GROUP BY substr(record_date, 1, 7)
                ORDER BY month DESC LIMIT 1
            """, (target["organization"], target["baseline_month"])).fetchone()
            baseline_total = float(baseline_row["total"] or 0)
            current_total = float(current_row["total"] or 0) if current_row else None
            target_amount = baseline_total * (1 - float(target["target_percent"]) / 100)
            if current_total is not None and baseline_total > 0:
                reduction = (baseline_total - current_total) / baseline_total * 100
                progress = min(100.0, max(0.0, reduction / float(target["target_percent"]) * 100))
                status = "Target achieved" if current_total <= target_amount else "In progress"
            else:
                reduction = None
                progress = 0.0
                status = "Add later-month data" if baseline_total > 0 else "No baseline data yet"
            target_results.append({
                "id": target["id"], "organization": target["organization"],
                "baseline_month": target["baseline_month"], "target_percent": float(target["target_percent"]),
                "baseline_total": baseline_total, "current_month": current_row["month"] if current_row else None,
                "current_total": current_total, "reduction": reduction, "progress": progress, "status": status
            })

    return render_template(
        "index.html",
        records=records,
        totals=totals,
        latest_esg=latest_esg,
        chart_data=chart_data,
        monthly_real_labels=monthly_real_labels,
        monthly_real_values=monthly_real_values,
        monthly_all_labels=monthly_all_labels,
        monthly_all_values=monthly_all_values,
        targets=target_results,
        factors=EMISSION_FACTORS,
        today=date.today().isoformat(),
    )

@app.route("/add-activity", methods=["POST"])
def add_activity():
    organization = request.form.get("organization", "").strip()
    record_date = request.form.get("record_date", "").strip()
    if not organization or not record_date:
        flash("Please enter an organization name and date.", "error")
        return redirect(url_for("index"))

    try:
        electricity = number_from_form("electricity_kwh")
        fuel = number_from_form("fuel_litres")
        waste = number_from_form("waste_kg")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("index"))

    electricity_emissions = electricity * EMISSION_FACTORS["electricity"]["factor"]
    fuel_emissions = fuel * EMISSION_FACTORS["fuel"]["factor"]
    waste_emissions = waste * EMISSION_FACTORS["waste"]["factor"]
    total = electricity_emissions + fuel_emissions + waste_emissions

    with connect_db() as db:
        db.execute("""
            INSERT INTO activity_records (
                organization, record_date, electricity_kwh, fuel_litres, waste_kg,
                electricity_emissions, fuel_emissions, waste_emissions, total_emissions, record_source
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'manual')
        """, (
            organization, record_date, electricity, fuel, waste,
            electricity_emissions, fuel_emissions, waste_emissions, total
        ))

    flash(f"Activity saved. Estimated emissions: {total:.2f} kg CO2e.", "success")
    return redirect(url_for("index"))

@app.route("/upload-dataset", methods=["POST"])
def upload_dataset():
    uploaded = request.files.get("dataset_file")
    if not uploaded or not uploaded.filename:
        flash("Choose a CSV file first.", "error")
        return redirect(url_for("index"))
    if not uploaded.filename.lower().endswith(".csv"):
        flash("Please upload a .csv file. Excel files should be saved as CSV first.", "error")
        return redirect(url_for("index"))
    try:
        # utf-8-sig also handles CSV files saved by Excel with a BOM.
        text_stream = TextIOWrapper(uploaded.stream, encoding="utf-8-sig", newline="")
        reader = csv.DictReader(text_stream)
        required = {"organization", "reporting_date", "electricity", "fuel", "waste"}
        headers = {h.strip().lower() for h in (reader.fieldnames or []) if h}
        if not required.issubset(headers):
            raise ValueError("CSV columns must be: organization, reporting_date, electricity, fuel, waste.")
        # Normalize headings to the expected lowercase names.
        reader.fieldnames = [h.strip().lower() for h in reader.fieldnames]
        rows = []
        seen_keys = set()
        for line_number, row in enumerate(reader, start=2):
            if line_number > 5002:
                raise ValueError("Upload limit is 5,000 data rows per file.")
            organization = (row.get("organization") or "").strip()
            record_date = (row.get("reporting_date") or "").strip()
            if not organization:
                raise ValueError(f"Row {line_number}: organization cannot be empty.")
            try:
                parsed_date = date.fromisoformat(record_date)
            except ValueError:
                raise ValueError(f"Row {line_number}: reporting_date must use YYYY-MM-DD format.")
            electricity = parse_nonnegative(row, "electricity", line_number)
            fuel = parse_nonnegative(row, "fuel", line_number)
            waste = parse_nonnegative(row, "waste", line_number)
            ee, fe, we, total = calculate_emissions(electricity, fuel, waste)
            canonical = f"csv-v1|{organization}|{parsed_date.isoformat()}|{electricity:.6f}|{fuel:.6f}|{waste:.6f}"
            import_key = hashlib.sha256(canonical.encode("utf-8")).hexdigest()
            if import_key in seen_keys:
                continue
            seen_keys.add(import_key)
            rows.append((organization, parsed_date.isoformat(), electricity, fuel, waste, ee, fe, we, total, "csv_upload", import_key))
        if not rows:
            flash("The CSV contains no data rows to import.", "error")
            return redirect(url_for("index"))
        with connect_db() as db:
            before = db.total_changes
            db.executemany("""INSERT OR IGNORE INTO activity_records
                (organization, record_date, electricity_kwh, fuel_litres, waste_kg,
                 electricity_emissions, fuel_emissions, waste_emissions, total_emissions, record_source, import_key)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""", rows)
            inserted = db.total_changes - before
        flash(f"CSV import complete: {inserted} new rows saved. Duplicate rows already imported were skipped. Uploaded data is labelled as CSV data.", "success")
    except (UnicodeDecodeError, csv.Error, ValueError) as error:
        flash(f"CSV import failed: {error}", "error")
    return redirect(url_for("index"))


@app.route("/add-target", methods=["POST"])
def add_target():
    organization = request.form.get("target_organization", "").strip()
    baseline_month = request.form.get("baseline_month", "").strip()
    raw_percent = request.form.get("target_percent", "").strip()
    if not organization or not baseline_month:
        flash("Enter an organization and baseline month.", "error")
        return redirect(url_for("index") + "#targets")
    try:
        # Month must be in YYYY-MM format.
        if len(baseline_month) != 7 or date.fromisoformat(baseline_month + "-01").strftime("%Y-%m") != baseline_month:
            raise ValueError
        target_percent = float(raw_percent)
        if not 0 < target_percent <= 100:
            raise ValueError
    except ValueError:
        flash("Choose a valid baseline month and a reduction target between 1 and 100 percent.", "error")
        return redirect(url_for("index") + "#targets")
    with connect_db() as db:
        db.execute("""
            INSERT INTO reduction_targets (organization, baseline_month, target_percent)
            VALUES (?, ?, ?)
            ON CONFLICT(organization, baseline_month) DO UPDATE SET
                target_percent = excluded.target_percent, created_at = CURRENT_TIMESTAMP
        """, (organization, baseline_month, target_percent))
    flash("Carbon reduction target saved. Add non-synthetic data for a later month to track progress.", "success")
    return redirect(url_for("index") + "#targets")


@app.route("/add-esg", methods=["POST"])
def add_esg():
    organization = request.form.get("esg_organization", "").strip()
    record_date = request.form.get("esg_date", "").strip()
    try:
        environmental = number_from_form("environmental_score")
        social = number_from_form("social_score")
        governance = number_from_form("governance_score")
        for name, score in [
            ("Environmental score", environmental),
            ("Social score", social),
            ("Governance score", governance),
        ]:
            if score > 100:
                raise ValueError(f"{name} must be between 0 and 100.")
    except ValueError as error:
        flash(str(error), "error")
        return redirect(url_for("index"))

    if not organization or not record_date:
        flash("Please enter an organization name and ESG reporting date.", "error")
        return redirect(url_for("index"))

    overall = (environmental + social + governance) / 3
    with connect_db() as db:
        db.execute("""
            INSERT INTO esg_records (
                organization, record_date, environmental_score,
                social_score, governance_score, overall_score
            ) VALUES (?, ?, ?, ?, ?, ?)
        """, (organization, record_date, environmental, social, governance, overall))

    flash(f"ESG scores saved. Indicative overall score: {overall:.1f}/100.", "success")
    return redirect(url_for("index"))

@app.route("/export")
def export_csv():
    from io import StringIO

    with connect_db() as db:
        rows = db.execute("SELECT * FROM activity_records ORDER BY record_date").fetchall()
    output = StringIO()
    writer = csv.writer(output)
    writer.writerow([
        "id", "organization", "record_date", "electricity_kwh", "fuel_litres",
        "waste_kg", "electricity_emissions_kg_co2e", "fuel_emissions_kg_co2e",
        "waste_emissions_kg_co2e", "total_emissions_kg_co2e"
    ])
    for row in rows:
        writer.writerow([row[key] for key in row.keys()])
    return Response(
        output.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=sustainability_report.csv"},
    )

if __name__ == "__main__":
    init_db()
    load_synthetic_sample_data()
    app.run(debug=True)
