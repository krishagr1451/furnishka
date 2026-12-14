-- 1. Lead count by lifecycle stage
SELECT lifecycle_stage, COUNT(*) AS lead_count
FROM lead_routing
GROUP BY lifecycle_stage
ORDER BY lead_count DESC, lifecycle_stage;

-- 2. Workload by team and priority
SELECT team, priority, COUNT(*) AS lead_count
FROM lead_routing
GROUP BY team, priority
ORDER BY
  CASE priority WHEN 'P1' THEN 1 WHEN 'P2' THEN 2 ELSE 3 END,
  team;

-- 3. Customer lifetime value in the 90-day renewal window
-- The window is 2026-11-16 through 2027-02-14.
SELECT COUNT(DISTINCT lead_id) AS renewal_customer_count,
       ROUND(SUM(amount), 2) AS renewal_lifetime_value
FROM orders
WHERE contract_end_date >= '2026-11-16'
  AND contract_end_date <= '2027-02-14';

-- 4. Source share of SQL-or-better leads
WITH classified AS (
  SELECT l.source,
         CASE WHEN r.lifecycle_stage IN ('SQL', 'Opportunity')
                   OR EXISTS (SELECT 1 FROM orders o WHERE o.lead_id = l.lead_id)
              THEN 1 ELSE 0 END AS sql_or_better
  FROM leads l
  JOIN lead_routing r ON r.lead_id = l.lead_id
)
SELECT source,
       COUNT(*) AS lead_count,
       ROUND(100.0 * SUM(sql_or_better) / COUNT(*), 2) AS sql_or_better_share_pct
FROM classified
GROUP BY source
ORDER BY sql_or_better_share_pct DESC, lead_count DESC;

-- 5. High-severity open or escalated ticket customers, ranked by value
WITH order_value AS (
  SELECT lead_id, SUM(amount) AS customer_value
  FROM orders
  GROUP BY lead_id
),
active_high_tickets AS (
  SELECT lead_id, COUNT(*) AS active_high_ticket_count
  FROM tickets
  WHERE status IN ('Open', 'Pending', 'Escalated')
    AND severity = 'High'
  GROUP BY lead_id
)
SELECT l.lead_id, l.company, ov.customer_value, aht.active_high_ticket_count
FROM leads l
JOIN order_value ov ON ov.lead_id = l.lead_id
JOIN active_high_tickets aht ON aht.lead_id = l.lead_id
ORDER BY ov.customer_value DESC, l.lead_id;

/*
Actual sample results from the 2026-11-16 run:

1. Stage counts: Marketing Nurture 42; Dormant 38; SQL 35; Subscriber 27;
   Opportunity 23; MQL 22; Win-back 19; Reactivation 18; Renewal 9; Service 7.
2. Team workload was 56 Reactivation/P3, 43 Inside Sales/P1,
   42 Marketing Nurture/P3, 27 Account Management/P2, 22 Marketing Nurture/P2,
   19 Win-back/P2, 15 Enterprise Sales/P1, 9 Renewals/P1 and 7 Service/P1.
3. Renewal window: 12 customers, $423,000 lifetime value.
4. SQL-or-better source share: Paid Search 61.76%, Trade Show 60.00%,
   Website 52.50%, Referral 50.00%, Webinar 47.06%, Outbound 40.63%,
   Partner 38.89%.
5. High-severity customers, ranked by order value:
   L0118 $120,000; L0139 $60,000; L0175 $60,000; L0228 $24,000;
   L0133 $12,000; L0037 $5,000; L0123 $5,000.

*/
