from datetime import date

from src.routing import calculate_score, route_lead


def lead(**overrides):
    result = {
        "_status": "New",
        "_created": date(2026, 10, 1),
        "_company_size": 100,
    }
    result.update(overrides)
    return result


def activity(activity_id, activity_type, activity_date):
    return {
        "activity_id": activity_id,
        "activity_type": activity_type,
        "_activity_date": activity_date,
    }


def test_duplicate_and_future_activities_do_not_add_score():
    as_of = date(2026, 11, 16)
    activities = [
        activity("A1", "demo_request", date(2026, 11, 10)),
        activity("A1", "demo_request", date(2026, 11, 10)),
        activity("A2", "meeting", date(2026, 11, 20)),
    ]
    assert calculate_score(activities, as_of) == 25


def test_high_severity_ticket_precedes_sales():
    stage, team, priority, _ = route_lead(
        lead(),
        [activity("A1", "demo_request", date(2026, 11, 10))],
        [{"_stage": "Negotiation"}],
        [],
        [{"_status": "Open", "_severity": "High"}],
        date(2026, 11, 16),
    )
    assert (stage, team, priority) == ("Service", "Service", "P1")


def test_renewal_precedes_opportunity():
    stage, team, priority, _ = route_lead(
        lead(),
        [],
        [],
        [{"_contract_end": date(2026, 12, 15)}],
        [],
        date(2026, 11, 16),
    )
    assert (stage, team, priority) == ("Renewal", "Renewals", "P1")


def test_sql_threshold():
    as_of = date(2026, 11, 16)
    activities = [
        activity("A1", "demo_request", date(2026, 11, 10)),
        activity("A2", "meeting", date(2026, 11, 10)),
        activity("A3", "call", date(2026, 11, 10)),
        activity("A4", "demo_request", date(2026, 11, 10)),
    ]
    stage, team, _, _ = route_lead(
        lead(), activities, [], [], [], as_of,
    )
    assert stage == "SQL"
    assert team == "Inside Sales"
