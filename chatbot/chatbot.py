"""The brain of the chatbot: question -> SQL -> answer.

1. Load a safe copy of the clean data
2. Ask Gemini to write a SQL query
3. Check that the query only reads data
4. Run the query on our data
5. Ask Gemini for a short insight about the result
6. Check that every number in the insight is in the result
"""
import json
import re
import time
from pathlib import Path

import duckdb
import requests

FOLDER = Path(__file__).resolve().parent
DATABASE = FOLDER.parent / "Clean data" / "wallet.duckdb"
URL = "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"

# Read the settings from the .env file. The key is never written in the code.
settings = {}
for line in (FOLDER / ".env").read_text(encoding="utf-8-sig").splitlines():
    if "=" in line:
        name, value = line.split("=", 1)
        settings[name.strip()] = value.strip()


# ===== Step 1: Load a safe copy of the data =====
# The copy lives in memory, so nothing can change the real file.
# user_id becomes a meaningless number and birth_year is left out,
# so personal data never reaches Gemini or the answers.
def load_data():
    con = duckdb.connect()
    con.execute(f"ATTACH '{DATABASE.as_posix()}' AS file (READ_ONLY)")
    con.execute("""
        CREATE TEMP TABLE numbers AS
        SELECT user_id, ROW_NUMBER() OVER (ORDER BY HASH(user_id)) AS customer_number
        FROM (SELECT user_id FROM file.customers UNION SELECT user_id FROM file.transactions)
    """)
    con.execute("""
        CREATE TABLE transactions AS
        SELECT customer_number, CAST(date AS DATE) AS date, product_category, product_name,
               merchant_name, payment_method, transaction_status, device_type, location,
               amount, transaction_fee, cashback, tpv, mdr_revenue, net_revenue
        FROM file.transactions JOIN numbers USING (user_id)
    """)
    con.execute("""
        CREATE TABLE customers AS
        SELECT customer_number, CAST(signup_date AS DATE) AS signup_date, signup_channel,
               nationality, gender, city, kyc_status
        FROM file.customers JOIN numbers USING (user_id)
    """)
    con.execute("""
        CREATE TABLE merchants AS
        SELECT merchant_name, merchant_category, mdr_rate FROM file.merchants
    """)
    con.execute("DROP TABLE numbers")
    con.execute("DETACH file")
    con.execute("SET enable_external_access = false")  # queries cannot open any file
    con.execute("SET lock_configuration = true")       # and cannot turn that back on
    return con


con = load_data()


# ===== What Gemini needs to know. It sees column names and categories, not customers =====
def describe_data():
    text = ""
    for table in ["transactions", "customers", "merchants"]:
        columns = con.cursor().execute(f"DESCRIBE {table}").fetchall()
        text += table + ": " + ", ".join(f"{c[0]} ({c[1]})" for c in columns) + "\n"
    for table, column in [("transactions", "product_category"), ("transactions", "payment_method"),
                          ("customers", "signup_channel"), ("customers", "nationality"), ("customers", "city")]:
        values = con.cursor().execute(f"SELECT DISTINCT {column} FROM {table} ORDER BY 1").fetchall()
        text += f"Values of {column}: " + ", ".join(v[0] for v in values) + "\n"
    return text


INSTRUCTIONS = f"""You write DuckDB SQL for a digital wallet company in Saudi Arabia.
Reply with JSON only:
{{"can_answer": true, "sql": "SELECT ..."}} or {{"can_answer": false, "reason": "..."}}

{describe_data()}
Rules:
- tpv and net_revenue are ready to SUM. They are 0 when the payment was not Successful.
- cashback and transaction_fee: use only rows where transaction_status = 'Successful'.
- transaction_status is Successful, Failed, Pending or Refunded. Failure rate = Failed / all attempts.
- Dates run from 2025-01-01 to 2026-11-30. 737 payments have no date.
- An active customer has at least one Successful payment.
- Revenue per signup: start from customers, LEFT JOIN transactions, divide by COUNT(DISTINCT customer_number).
- Round money to 2 decimals. Calculate percentages in SQL.
- can_answer is false if the data does not have the information (such as marketing spend, profit or reasons),
  if the question asks for personal details, or if it asks to change or delete data.
- The question can be in English or Arabic. Write the reason in the same language as
  the question (an English question gets an English reason), with no numbers."""


def ask_gemini(messages):
    for wait in [3, 8, 0]:  # if Gemini is busy or slow, wait and try again
        try:
            reply = requests.post(URL, timeout=60,
                                  headers={"Authorization": "Bearer " + settings["GEMINI_API_KEY"]},
                                  json={"model": settings["GEMINI_MODEL"], "messages": messages, "temperature": 0})
        except requests.Timeout:
            if wait == 0:
                raise
            continue
        if reply.status_code not in [500, 502, 503, 504]:
            break
        time.sleep(wait)
    reply.raise_for_status()
    return reply.json()["choices"][0]["message"]["content"]


# ===== Step 3: Only one SELECT query is allowed =====
def check_query(sql):
    queries = duckdb.extract_statements(sql)
    if len(queries) != 1 or queries[0].type != duckdb.StatementType.SELECT:
        raise ValueError("Only one SELECT query is allowed")


# ===== Step 4: Run the query on our data =====
def run_query(sql):
    check_query(sql)
    return con.cursor().execute(sql).df().head(50)


# ===== Step 6: Every number in the insight must be in the result or the question =====
def find_wrong_numbers(insight, table, question):
    pattern = r"\d[\d,]*\.?\d*"
    allowed = [float(n.replace(",", "")) for n in re.findall(pattern, table.to_csv(index=False) + " " + question)]
    wrong = []
    for text in re.findall(pattern, insight):
        text = text.rstrip(".,")
        decimals = len(text.split(".")[1]) if "." in text else 0
        if float(text.replace(",", "")) not in [round(n, decimals) for n in allowed]:
            wrong.append(text)
    return wrong


# ===== All the steps together =====
def answer(question):
    messages = [{"role": "system", "content": INSTRUCTIONS}, {"role": "user", "content": question}]
    sql = table = problem = None

    for attempt in range(2):  # if the query fails, Gemini gets one chance to fix it
        reply = ask_gemini(messages)
        try:
            plan = json.loads(reply[reply.index("{"):reply.rindex("}") + 1], strict=False)
            if not plan["can_answer"]:
                return {"text": "I cannot answer this from the data. " + plan.get("reason", ""), "sql": None, "table": None}
            sql = plan["sql"]
            table = run_query(sql)
            break
        except Exception as error:
            problem = error
            messages += [{"role": "assistant", "content": reply},
                         {"role": "user", "content": f"That did not work: {error}. Send corrected JSON."}]

    if table is None:
        return {"text": f"I could not write a working query. {problem}", "sql": sql, "table": None}
    if table.empty or table.isna().all(axis=None):
        return {"text": "The query worked, but there is no matching data.", "sql": sql, "table": table}

    insight = ask_gemini([
        {"role": "system", "content": "Answer the question in one sentence, then add one short business insight. "
                                      "Copy numbers exactly from the result. Do not calculate new numbers or guess reasons. "
                                      "Net revenue is transaction fees plus merchant commission minus cashback, nothing else. "
                                      "Amounts are in SAR. Use the language of the question."},
        {"role": "user", "content": f"Question: {question}\nResult:\n{table.to_csv(index=False)}"}])
    if find_wrong_numbers(insight, table, question):
        insight = "Here is the result. I removed the written summary because it had a number that is not in the data."
    return {"text": insight, "sql": sql, "table": table}
