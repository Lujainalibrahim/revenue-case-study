"""Clean the raw files. The step numbers are the same as in the notebook.

Run:    python clean.py
Reads:  the 3 CSV files in "Raw data" (they are never changed)
Writes: clean tables, the data quality log and wallet.duckdb into this folder
"""
from pathlib import Path

import duckdb
import pandas as pd

out = Path(__file__).resolve().parent   # Clean data
raw_folder = out.parent / "Raw data"

log = []


def note(issue, rows, action, why):
    """Add one line to the data quality log."""
    log.append({"issue": issue, "rows": int(rows), "action": action, "why": why})


# ===== Step 1: Read the files =====
t = pd.read_csv(raw_folder / "wallet_transactions.csv", dtype=str)  # t = transactions
m = pd.read_csv(raw_folder / "merchants.csv", dtype=str)            # m = merchants
c = pd.read_csv(raw_folder / "customers.csv", dtype=str)            # c = customers

# ===== Step 2: Transaction status =====
before = t["transaction_status"]
s = t["transaction_status"].str.strip().str.lower()
s = s.replace({"success": "successful", "declined": "failed"})
t["transaction_status"] = s.str.capitalize()
note("Status written in 16 ways", (t["transaction_status"] != before).sum(), "One spelling for each of 4 statuses",
     "Otherwise about 3% of successful payments are missed. Declined joins Failed: no money moved")

# ===== Step 3: Missing values =====
note("Missing merchant_id", t["merchant_id"].isna().sum(), "Filled from the merchant name", "Needed for the commission rate")
note("Missing location", t["location"].isna().sum(), "Unknown", "Cannot be known, guessing would be wrong")
note("Missing payment_method", t["payment_method"].isna().sum(), "Unknown", "Cannot be known, guessing would be wrong")

m["key"] = m["merchant_name"].str.strip().str.lower()
ids = dict(zip(m["key"], m["merchant_id"]))
key = t["merchant_name"].str.strip().str.lower()
t["merchant_id"] = t["merchant_id"].fillna(key.map(ids))
t["payment_method"] = t["payment_method"].fillna("Unknown")
t["location"] = t["location"].fillna("Unknown")

# ===== Step 4: Amounts =====
note("Amount stored as text (SAR or comma)", t["product_amount"].str.contains("SAR|,", na=False).sum(),
     "Converted to a number", "Text cannot be summed")
a = t["product_amount"].str.replace("SAR", "").str.replace(",", "").str.strip()
t["amount"] = pd.to_numeric(a)
t["loyalty_points"] = pd.to_numeric(t["loyalty_points"])

ok = t["transaction_status"] == "Successful"
points = t["loyalty_points"]  # 1 point for every SAR 10, rounded down

note("Negative amount", (t["amount"] < 0).sum(), "Removed the minus sign",
     "Successful ones earned normal points, and refunds have their own status")
t["amount"] = t["amount"].abs()

note("Placeholder amount 9999999", (t["amount"] == 9999999).sum(), "Treated as missing", "Not a real payment")
t.loc[t["amount"] == 9999999, "amount"] = None

small = t["amount"] / 100
wrong = ok & (t["amount"] // 10 != points) & (small // 10 == points)
t.loc[wrong, "amount"] = small
note("Amount 100 times too large", wrong.sum(), "Divided by 100",
     "The result matches the loyalty points. 8 of these are test rows, removed in step 5")

missing = ok & t["amount"].isna()
t.loc[missing, "amount"] = points * 10 + 5
t["amount_estimated"] = missing
note("Missing amount, successful payment (includes placeholders)", missing.sum(), "Estimated as points x 10 + 5",
     "The error is never more than SAR 5")
note("Missing amount, unsuccessful payment", t["amount"].isna().sum(), "Left empty", "Not part of TPV")

# ===== Step 5: Test accounts and duplicates =====
test = t["user_id"].str.startswith("TEST")
note("Test accounts (TEST_)", test.sum(), "Removed", "Used by staff to try the app, not real customers")
t = t[~test].copy()

note("Exact duplicate rows", t.duplicated().sum(), "Kept one copy", "The same record exported twice")
t = t.drop_duplicates()

t = t.sort_values("transaction_status", ascending=False)  # puts Successful first
note("Same transaction_id as Pending and Successful", t.duplicated("transaction_id").sum(), "Kept Successful",
     "Pending is a step on the way, Successful is the final result")
t = t.drop_duplicates("transaction_id")

# ===== Step 6: Dates =====
raw = t["transaction_datetime"]
note("Date written as DD/MM/YYYY", raw.str.contains("/", na=False).sum(), "Read with the day first",
     "The first number reaches 31, the second stops at 12")
note("Missing date", raw.isna().sum(), "Left empty", "Counted in totals, not in monthly numbers")
d1 = pd.to_datetime(raw, format="%Y-%m-%d %H:%M:%S", errors="coerce")
d2 = pd.to_datetime(raw, format="%d/%m/%Y %H:%M", errors="coerce")
t["date"] = d1.fillna(d2)

late = t["date"] >= "2026-12-01"
note("Date in 2029", late.sum(), "Date emptied, payment kept", "The data ends in November 2026")
t.loc[late, "date"] = pd.NaT

# ===== Step 7: Payments loaded twice, 14 to 16 September 2026 =====
same = ["user_id", "merchant_id", "product_name", "amount", "date"]
window = (t["date"] >= "2026-09-14") & (t["date"] < "2026-09-17")
replay = window & t.duplicated(same)
note("14-16 Sep 2026 payments repeated under new IDs", replay.sum(), "Kept one copy",
     "Same customer, merchant, product, amount and second. Only 1 other case in the data")
t = t[~replay].copy()

# ===== Step 8: Categories and merchants =====
before = t["product_category"]
cat = t["product_category"].str.strip().str.lower()
cat = cat.str.replace("3", "e").str.replace("  ", " ")
t["product_category"] = cat.str.title()
note("Category written in 63 ways", (t["product_category"] != before).sum(), "One spelling for each of 11 categories",
     "Capital letters, extra spaces, and 3 typed instead of e")

m["merchant_name"] = m["merchant_name"].str.strip()
m = m.sort_values("merchant_name", ascending=False)  # puts Jahez before JAHEZ
note("Merchant listed twice", m.duplicated("merchant_id").sum(), "Kept one row",
     "Joining the tables would count that merchant's payments twice")
m = m.drop_duplicates("merchant_id").drop(columns="key")

note("Missing merchant_name", t["merchant_name"].isna().sum(), "Filled from merchant_id", "The ID gives the official name")
names = dict(zip(m["merchant_id"], m["merchant_name"]))
t["merchant_name"] = t["merchant_id"].map(names)

# ===== Step 9: Customers =====
before = c[["city", "nationality", "gender"]].copy()
city = c["city"].str.strip().str.lower()
city = city.replace({"ruh": "riyadh", "الرياض": "riyadh",
                     "jiddah": "jeddah", "جدة": "jeddah",
                     "ad dammam": "dammam", "الدمام": "dammam"})
c["city"] = city.str.title()

nat = c["nationality"].str.strip().str.lower()
nat = nat.replace({"ksa": "saudi", "egypt": "egyptian",
                   "india": "indian", "pakistan": "pakistani"})
c["nationality"] = nat.str.title()

g = c["gender"].str.strip().str.lower()
g = g.replace({"m": "male", "f": "female"})
c["gender"] = g.str.title()
note("Customer city, nationality or gender written in different ways",
     (c[["city", "nationality", "gender"]] != before).any(axis=1).sum(), "One spelling for each value",
     "Includes Arabic names and short forms such as RUH and KSA")

raw = c["signup_date"]
d1 = pd.to_datetime(raw, format="%Y-%m-%d", errors="coerce")
d2 = pd.to_datetime(raw, format="%d/%m/%Y", errors="coerce")
c["signup_date"] = d1.fillna(d2)

c = c.drop(columns="email")  # personal data we do not need
note("Duplicate customers", c.duplicated().sum(), "Kept one row", "Identical once the spelling is fixed")
c = c.drop_duplicates()
note("Missing signup_channel", c["signup_channel"].isna().sum(), "Unknown", "Cannot be known, guessing would be wrong")
c["signup_channel"] = c["signup_channel"].fillna("Unknown")
note("Payment from a user not in customers.csv", (~t["user_id"].isin(c["user_id"])).sum(), "Kept",
     "Real payments: in TPV, but not in the signup channel analysis")

# ===== Step 10: Net revenue (zero unless Successful) =====
m["mdr_rate"] = m["mdr_rate"].astype(float)
t["mdr_rate"] = t["merchant_id"].map(dict(zip(m["merchant_id"], m["mdr_rate"])))
t["transaction_fee"] = t["transaction_fee"].astype(float)
t["cashback"] = t["cashback"].astype(float)

ok = t["transaction_status"] == "Successful"
t["tpv"] = t["amount"].where(ok, 0)
t["mdr_revenue"] = (t["amount"] * t["mdr_rate"]).where(ok, 0)
t["net_revenue"] = (t["transaction_fee"] + t["mdr_revenue"] - t["cashback"]).where(ok, 0)
t = t.drop(columns=["product_amount", "transaction_datetime"])

# ===== Checks: the script stops here if something is wrong =====
assert t["transaction_id"].is_unique
assert c["user_id"].is_unique
assert m["merchant_id"].is_unique
assert t["product_category"].nunique() == 11
assert (t.loc[ok, "amount"] // 10 == t.loc[ok, "loyalty_points"]).all()

# ===== Save =====
quality = pd.DataFrame(log)
(out / "wallet.duckdb").unlink(missing_ok=True)
con = duckdb.connect(str(out / "wallet.duckdb"))
for name, df in {"transactions": t, "customers": c, "merchants": m, "data_quality_log": quality}.items():
    df.to_csv(out / f"{name}.csv", index=False, encoding="utf-8-sig")
    con.execute(f"CREATE TABLE {name} AS SELECT * FROM df")
con.close()

print(quality[["issue", "rows"]].to_string(index=False))
print("Clean rows: ", len(t))
print("TPV:        ", round(t["tpv"].sum(), 2))
print("Net revenue:", round(t["net_revenue"].sum(), 2))
