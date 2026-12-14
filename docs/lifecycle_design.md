# Lifecycle Design

`2026-11-16` is the fixed pipeline date. A lead receives exactly one stage and team.

## Lifecycle stages

| Stage | Entry condition | Owning team |
|---|---|---|
| Service | Active (Open, Pending or Escalated) ticket, especially High severity | Service |
| Renewal | Customer contract end date is from today through 90 days | Renewals |
| Subscriber - Onboarding | Customer with an active contract created in the last 30 days | Customer Success (Onboarding) |
| Subscriber | Lead has at least one valid order and no nearer precedence condition | Account Management |
| Win-back | Former customer with all contracts expired, or appropriate Lost status | Win-back |
| Opportunity | At least one open Qualification, Proposal or Negotiation opportunity | Enterprise Sales at company size 500+, otherwise Inside Sales |
| SQL | Lead score at least 60 | Enterprise Sales at company size 500+, otherwise Inside Sales |
| MQL | Lead score at least 30 | Marketing Nurture |
| Reactivation | Lost, Disqualified or no activity in the last 90 days | Reactivation |
| Marketing Nurture | Lead remains with limited sales intent | Marketing Nurture |

## Routing precedence

Routing is evaluated in this order:

1. High-severity active support ticket
2. Contract in the 90-day renewal window
3. Recently created active customer (onboarding)
4. Lost or Disqualified lead / expired customer
5. Active customer
6. Open sales opportunity
7. SQL
8. MQL
9. Dormant/reactivation
10. Marketing nurture

The precedence favors urgent customer consequences and existing revenue before prospect intent. A lead cannot enter more than one stage.

## Assumed business rules

1. **SQL threshold is 60 and MQL threshold is 30.** Confirm whether marketing and sales have a jointly agreed threshold and whether scores should decay.
2. **Enterprise accounts have at least 500 employees.** Confirm the commercial segmentation threshold.
3. **Renewal means contract end within 90 days.** Confirm whether renewal outreach starts 120, 90 or 60 days before expiry.
4. **A lead with an order is a customer.** Confirm whether paid trial or pending contract states should differ.
5. **A lead is dormant after 90 days without valid, non-future activity.** Confirm the desired inactivity period.
6. **High-severity active tickets override sales routing.** Confirm whether Escalated status should also override in every case.
