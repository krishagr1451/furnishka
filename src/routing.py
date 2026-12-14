from datetime import timedelta


ACTIVITY_WEIGHTS = {
    "demo_request": 25,
    "meeting": 20,
    "form_submit": 15,
    "call": 10,
    "email_open": 3,
    "web_visit": 1,
}

SQL_THRESHOLD = 60
MQL_THRESHOLD = 30


def calculate_score(activities, as_of):
    seen = set()
    score = 0
    for activity in activities:
        activity_id = activity["activity_id"]
        activity_date = activity["_activity_date"]
        if activity_id in seen or activity_date is None or activity_date > as_of:
            continue
        seen.add(activity_id)
        score += ACTIVITY_WEIGHTS.get(activity["activity_type"].strip().lower(), 0)
    return score


def route_lead(
    lead,
    activities,
    opportunities,
    orders,
    tickets,
    as_of,
    sql_threshold=SQL_THRESHOLD,
    mql_threshold=MQL_THRESHOLD,
):
    company_size = lead.get("_company_size", lead.get("company_size"))
    score = calculate_score(activities, as_of)
    open_tickets = [
        ticket for ticket in tickets
        if ticket["_status"] in {"Open", "Pending", "Escalated"}
    ]
    high_tickets = [
        ticket for ticket in open_tickets
        if ticket["_severity"] == "High"
    ]
    if high_tickets:
        return "Service", "Service", "P1", \
            "Active high-severity support ticket requires immediate service follow-up"

    open_orders = [order for order in orders if order["_contract_end"] >= as_of]
    renewal_orders = [
        order for order in open_orders
        if as_of <= order["_contract_end"] <= as_of + timedelta(days=90)
    ]
    if renewal_orders:
        return "Renewal", "Renewals", "P1", "Customer contract ends within 90 days"

    expired_orders = [order for order in orders if order["_contract_end"] < as_of]
    if orders and open_orders:
        days_since_created = (as_of - lead["_created"]).days if lead["_created"] else 999
        if days_since_created <= 30:
            return "Subscriber - Onboarding", "Customer Success (Onboarding)", "P2", \
                "Recently created customer with an active contract"

    if lead["_status"] in {"Lost", "Disqualified"}:
        if expired_orders:
            return "Win-back", "Win-back", "P3", "Former customer has an expired contract"
        return "Reactivation", "Reactivation", "P3", "Lead is lost or disqualified"

    if orders:
        if expired_orders:
            return "Win-back", "Win-back", "P2", "Customer contract has expired"
        return "Subscriber", "Account Management", "P2", "Lead has at least one order"

    open_opportunities = [
        opportunity for opportunity in opportunities
        if opportunity["_stage"] in {"Qualification", "Proposal", "Negotiation"}
    ]
    if open_opportunities:
        stages = {opportunity["_stage"] for opportunity in open_opportunities}
        reason = "Active opportunity in " + ", ".join(sorted(stages))
        if company_size is not None and company_size >= 500:
            return "Opportunity", "Enterprise Sales", "P1", reason
        return "Opportunity", "Inside Sales", "P1", reason

    if score >= sql_threshold:
        team = "Enterprise Sales" if company_size is not None and company_size >= 500 else "Inside Sales"
        return "SQL", team, "P1", f"Lead score {score} meets the SQL threshold of {sql_threshold}"
    if score >= mql_threshold:
        return "MQL", "Marketing Nurture", "P2", f"Lead score {score} meets the MQL threshold of {mql_threshold}"

    recent_activities = [
        activity for activity in activities
        if activity["_activity_date"] is not None
        and as_of - timedelta(days=90) <= activity["_activity_date"] <= as_of
    ]
    if not recent_activities:
        return "Dormant", "Reactivation", "P3", "No recent activity within 90 days"
    return "Marketing Nurture", "Marketing Nurture", "P3", "Lead has limited sales intent"
