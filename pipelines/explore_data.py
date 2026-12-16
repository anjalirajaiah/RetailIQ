
import pandas as pd
from pathlib import Path

# Dataset location
file_path = (
    Path(__file__).resolve().parents[1]
    / "data"
    / "raw"
    / "online_retail_II.xlsx"
)

# Open Excel workbook
excel = pd.ExcelFile(file_path)

# Display sheet names
print("Available sheets:")
print(excel.sheet_names)

# Inspect each worksheet
for sheet in excel.sheet_names:

    df = pd.read_excel(excel, sheet_name=sheet, nrows=5)

    print("\nSheet Name:", sheet)

    print("\nColumn Names:")
    print(df.columns.tolist())

    print("\nFirst Five Records:")
    print(df.head())

    print("\nData Types:")
    print(df.dtypes)
