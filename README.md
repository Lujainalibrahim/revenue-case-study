# Wallet revenue case study

**Question:** how is revenue performing, and where should we focus in Q1 2027?

**Answer:** from June to November 2026, payments (TPV) grew 38% but net revenue grew only 1%. In July, gaming cashback jumped from 0.3% to about 8.7% of the payment, while we earn 1.2% commission. Every month since then, gaming has lost money.

| Focus for Q1 2027 | Why | Expected effect |
|---|---|---|
| 1. Return gaming cashback to 0.3% | Gaming lost SAR 8,752 from September to November 2026 | About SAR 9,800 more net revenue a quarter |
| 2. Offer a first transfer to expats, near payday | Transfers bring 45% of net revenue. 1,258 active expats have not sent one in 2026 | About SAR 2,500 a quarter if 10% accept (assumption), before the cost of the offer |
| 3. Move some paid social budget to referrals | SAR 17.1 against SAR 4.2 per signup in the first 180 days | About SAR 700 for each quarter of signups if half is replaced, before marketing cost |

## Files
| File | What it is |
|---|---|
| `Raw data/` | The three original CSV files, not changed |
| `Clean data/clean.py` | Cleans the data, step by step |
| `Clean data/` | Clean tables, the database and `data_quality_log.csv` |
| `Notebooks/tiqmocase.ipynb` | How I found each data problem and what I decided |
| `Notebooks/insights.ipynb` | Charts and the three insights |
| `SQL/analysis.sql` | The five SQL questions |
| `Dashboard/tiqmo_dashboard.pbix` | Power BI dashboard, two pages |
| `chatbot/` | The data assistant and its tests |

## How to run it
You need Python 3.12. Open a terminal in this folder:

```
pip install -r requirements.txt
python "Clean data/clean.py"
python SQL/run_sql.py
```

Open the notebooks with Jupyter and the dashboard with Power BI Desktop. The dashboard already contains the data.

**Chatbot:** get a free key from Google AI Studio. Copy `chatbot/env_example.txt`, name the copy `.env`, and put your key in it. Then:

```
cd chatbot
python -m streamlit run app.py
python test_chatbot.py
```

## Decisions and assumptions
- **Declined counts as Failed**, because no money moved in either case.
- **Loyalty points check the amounts.** Customers earn 1 point for every SAR 10, rounded down. I found this rule in the data. It showed that negative amounts are sign errors and that some amounts were 100 times too large.
- **Missing amounts on successful payments are estimated** as points x 10 + 5. The error is never more than SAR 5.
- **273 payments from 14 to 16 September 2026 were removed.** They repeat other payments exactly, to the second, under new IDs. I treat them as a batch loaded twice.
- **737 payments have no usable date.** They count in totals, but not in monthly numbers.
- **120 payments belong to users who are not in the customer file.** They count in TPV, but not in the channel analysis.
- **Active customer** means at least one successful payment.
- **Failure rate** is failed payments divided by all attempts.

## How I checked the work
- **Data:** `clean.py` stops if an ID repeats, a category is unknown, or a successful amount does not match its loyalty points. Python, SQL and Power BI give the same totals: TPV 15,862,096.95 and net revenue 180,183.88.
- **Insight:** the gaming change starts on exactly 1 July, happens in no other category, and stays the same without the estimated amounts.
- **Chatbot:** nine questions compared with my own SQL. All numbers matched, but one written explanation is still not fully right. See `chatbot/test_report.md`.

## The chatbot
- **Model:** Google Gemini free tier (`gemini-3.1-flash-lite`; the first tests also used `gemini-3.5-flash`).
- Gemini writes a SQL query, and my code runs it on the clean data. The query is shown with every answer.
- It works on a copy in memory and accepts only one SELECT query, so it cannot change or delete data.
- Google can use free-tier content to improve its products. So emails, user IDs and birth years are never sent.

## Questions I would ask the business
- Why did the gaming cashback change in July, and was it planned?
- What does one signup cost in each channel?
- Some transfer fees are 17.25 and 23, which equal 15 and 20 plus 15% VAT. Do they include VAT? If yes, revenue is slightly overstated.

## What I would improve
- An automatic alert when cashback is higher than commission, or when payment failures rise. It would have found the gaming problem in the first days of July.
- A small test of the transfer offer before sending it to everyone.
- Better written explanations in the chatbot. The numbers are checked, but the words are not.

## AI tools I used
I used Claude to explain payment terms, suggested the cleaning steps. It also helped to explain how to build a Power BI dashboard. I ran the steps, compared the results between Python, SQL and Power BI, and made the final decisions, such as counting Declined as Failed, keeping payments without a date, and the gaming recommendation. The chatbot itself uses Google Gemini but claude helped with builidin the chatbot
