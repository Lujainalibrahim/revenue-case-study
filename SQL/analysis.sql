-- SQL analysis (DuckDB). Uses "Clean data/wallet.duckdb", created by clean.py.
-- tpv and net_revenue are already 0 for payments that were not successful.

-- Q1. Monthly TPV and net revenue, June to November 2026
SELECT strftime(date, '%Y-%m') AS month,
       ROUND(SUM(tpv), 2) AS tpv,
       ROUND(SUM(net_revenue), 2) AS net_revenue
FROM transactions
WHERE date >= '2026-06-01' AND date < '2026-12-01'
GROUP BY month
ORDER BY month;

-- Q2. TPV and net revenue by category (all time)
-- Includes payments without a date.
SELECT product_category,
       ROUND(SUM(tpv), 2) AS tpv,
       ROUND(SUM(net_revenue), 2) AS net_revenue
FROM transactions
GROUP BY product_category
ORDER BY net_revenue DESC;

-- Q3. Top 3 merchants by net revenue in each category, 2026
-- PARTITION BY restarts the ranking for each category. Utility Bills has only 2 merchants.
WITH totals AS (
    SELECT product_category,
           merchant_name,
           ROUND(SUM(net_revenue), 2) AS net_revenue
    FROM transactions
    WHERE date >= '2026-01-01'
    GROUP BY product_category, merchant_name
),
ranked AS (
    SELECT *,
           RANK() OVER (PARTITION BY product_category ORDER BY net_revenue DESC) AS place
    FROM totals
)
SELECT product_category, place, merchant_name, net_revenue
FROM ranked
WHERE place <= 3
ORDER BY product_category, place;

-- Q4. Signup channels: signups, active customers, net revenue per signup
-- Active = at least one successful payment.
-- LEFT JOIN keeps customers who signed up but never paid.
WITH revenue AS (
    SELECT user_id, SUM(net_revenue) AS net_revenue
    FROM transactions
    WHERE transaction_status = 'Successful'
    GROUP BY user_id
)
SELECT signup_channel,
       COUNT(*) AS signups,
       COUNT(revenue.user_id) AS active_customers,
       ROUND(SUM(COALESCE(net_revenue, 0)) / COUNT(*), 2) AS revenue_per_signup
FROM customers
LEFT JOIN revenue ON customers.user_id = revenue.user_id
GROUP BY signup_channel
ORDER BY revenue_per_signup DESC;

-- Q5. Five worst days for payment failures, by payment method (at least 10 attempts)
-- HAVING removes small groups, where one failure would look like a high rate.
SELECT CAST(date AS DATE) AS day,
       payment_method,
       COUNT(*) AS attempts,
       SUM(CASE WHEN transaction_status = 'Failed' THEN 1 ELSE 0 END) AS failed,
       ROUND(100.0 * failed / attempts, 1) AS failure_rate
FROM transactions
WHERE date IS NOT NULL
  AND payment_method <> 'Unknown'
GROUP BY day, payment_method
HAVING COUNT(*) >= 10
ORDER BY failure_rate DESC, attempts DESC
LIMIT 5;
