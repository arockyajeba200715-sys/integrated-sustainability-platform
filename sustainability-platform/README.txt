INTEGRATED SUSTAINABILITY INTELLIGENCE PLATFORM
===============================================

REQUIREMENTS
- Python 3.10 or newer
- VS Code
- Internet connection for the Chart.js CDN and Google Fonts (charts still need Chart.js to load)

PROJECT FILES
- app.py: Flask routes, database creation, carbon calculation, ESG scoring, CSV export
- templates/index.html: dashboard and input forms
- static/style.css: website design
- sustainability.db: created automatically on first run

WINDOWS SETUP IN VS CODE
1. Extract the ZIP file to a folder such as Desktop\sustainability-platform.
2. Open VS Code.
3. Choose File > Open Folder and select the extracted sustainability-platform folder.
4. Open Terminal > New Terminal.
5. Create a virtual environment:
   py -m venv .venv
6. Activate it in PowerShell:
   .\.venv\Scripts\Activate.ps1
   If PowerShell blocks activation, use Command Prompt terminal and run:
   .venv\Scripts\activate.bat
7. Install Flask:
   py -m pip install -r requirements.txt
8. Start the application:
   py app.py
9. Open this address in your browser:
   http://127.0.0.1:5000
10. To stop the server, return to the terminal and press Ctrl+C.

IF `py` DOES NOT WORK
Try `python --version`, then use `python -m venv .venv`,
`python -m pip install -r requirements.txt`, and `python app.py`.

FEATURES
- Activity data form for electricity, fuel, and waste
- Carbon emission calculations
- SQLite data storage
- Dashboard cards and charts
- ESG scores (simple equal-weight average)
- Rule-based sustainability recommendation
- CSV export

IMPORTANT PROJECT NOTES
- Emission factors in app.py are illustrative demonstration values only.
  Replace them with appropriate official factors and cite your sources before
  using real organizational data.
- The ESG score is a project-defined indicator score, not an official rating.
  Document the scoring rubric used for each indicator.
- This is a student prototype, not a certified ESG reporting system.
- The chart and font libraries are loaded from online CDNs, so internet access
  is needed for the graphs and external fonts.


NEW DATASET FEATURES
--------------------
- On first run with a new database, the app automatically inserts 500 clearly labelled fictional synthetic activity records.
- Existing databases are not reset. If your existing database already has any synthetic_sample row, automatic sample seeding is skipped. Your manually saved records remain intact.
- Use the Upload Dataset section to import CSV files. Required headers: organization,reporting_date,electricity,fuel,waste
- reporting_date format: YYYY-MM-DD. Quantities must be numeric and non-negative. Maximum 5,000 rows per upload.
- Exact duplicate CSV rows within a file are skipped; records already imported by the CSV importer are protected from re-import.
- The sample values and emission factors are for demonstration only. Do not describe synthetic data as real measurements.
- To use Excel data, choose Save As and select CSV UTF-8 (Comma delimited) (*.csv), then upload that CSV.
