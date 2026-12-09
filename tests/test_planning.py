from datetime import date, timedelta
from decimal import Decimal

from eventmind.config import local_today
from eventmind.planning import enrich_checklist, enrich_schedule, hard_checks, normalize_budget
from eventmind.prompts import devil_prompt, mastermind_prompt, workhorse_prompt
from eventmind.schemas import EventRequest


def sample_input(**overrides):
    data = {
        "event_type": "Community technology showcase",
        "date": (local_today() + timedelta(days=45)).isoformat(),
        "budget": "1250000.00",
        "currency": "NGN",
        "guests": 140,
        "location": "Port Harcourt, Nigeria",
        "event_format": "in_person",
        "notes": "Accessible venue and vegetarian options are important.",
    }
    data.update(overrides)
    return data


def test_budget_allocations_sum_to_exact_budget_and_include_reserve():
    draft = [
        {"category": "Venue and setup", "share_percent": "38", "notes": "Room, furniture and setup."},
        {"category": "Food and drinks", "share_percent": "32", "notes": "Catering for guests."},
        {"category": "Audio visual", "share_percent": "20", "notes": "Sound and display equipment."},
    ]
    lines = normalize_budget(draft, Decimal("1250000.17"))
    total = sum(Decimal(str(line["amount"])) for line in lines)
    contingency = next(line for line in lines if "contingency" in line["category"].lower())
    assert total == Decimal("1250000.17")
    assert Decimal("5") <= Decimal(str(contingency["share_percent"])) <= Decimal("15")
    assert len(lines) == 4


def test_budget_allocations_preserve_model_contingency_line():
    draft = [
        {"category": "Venue", "share_percent": "40", "notes": "Venue."},
        {"category": "Catering", "share_percent": "40", "notes": "Food."},
        {"category": "Contingency", "share_percent": "20", "notes": "Reserve."},
    ]
    lines = normalize_budget(draft, Decimal("100000"))
    contingency = next(line for line in lines if "contingency" in line["category"].lower())
    assert Decimal(str(contingency["share_percent"])) <= Decimal("15")
    assert sum(Decimal(str(line["amount"])) for line in lines) == Decimal("100000.00")


def test_schedule_and_checklist_dates_are_calculated_from_offsets():
    inp = sample_input()
    event_date = date.fromisoformat(inp["date"])
    schedule = enrich_schedule({"items": [
        {"day_offset": 0, "time": "10:00", "title": "Second event-day task", "details": "Continue the programme.", "owner": "Producer"},
        {"day_offset": -7, "time": "All day", "title": "Confirm vendors", "details": "Call vendors.", "owner": "Producer"},
        {"day_offset": 0, "time": "9:00", "title": "First event-day task", "details": "Open the venue.", "owner": "Producer"},
    ]}, inp)
    checklist = enrich_checklist({"items": [
        {"task": "Send invitations", "due_offset_days": -14, "priority": "high", "category": "Guests", "details": "Send the guest list."}
    ]}, inp)
    assert schedule["items"][0]["date"] == (event_date - timedelta(days=7)).isoformat()
    assert [item["title"] for item in schedule["items"][1:]] == ["Second event-day task", "First event-day task"]
    assert checklist["items"][0]["due"] == (event_date - timedelta(days=14)).isoformat()


def test_hard_checks_flag_short_schedule_and_unbalanced_budget():
    inp = sample_input()
    schedule_issues = hard_checks("schedule", {"items": []}, inp)
    budget_issues = hard_checks("budget", {"lines": [{"category": "Venue", "amount": 12}]}, inp)
    assert any("at least 8" in issue for issue in schedule_issues)
    assert any("event budget" in issue.lower() for issue in budget_issues)


def test_event_request_accepts_prompt_fields_and_optional_context():
    payload = EventRequest.model_validate(sample_input())
    assert payload.event_type == "Community technology showcase"
    assert payload.currency == "NGN"
    assert payload.guests == 140
    assert payload.event_format == "in_person"


def test_event_request_rejects_past_date_and_invalid_budget():
    try:
        EventRequest.model_validate(sample_input(date=(local_today() - timedelta(days=1)).isoformat()))
        assert False, "Past event dates must be rejected."
    except ValueError:
        pass
    try:
        EventRequest.model_validate(sample_input(budget="0"))
        assert False, "A zero budget must be rejected."
    except ValueError:
        pass


def test_prompts_restate_agent_roles_and_guardrails():
    inp = sample_input()
    assert "exactly three work packages" in mastermind_prompt(inp)
    assert "day_offset" in workhorse_prompt("schedule", inp, "Build milestones.")
    assert "supplier prices" in devil_prompt("budget", inp, {"lines": []}, [])
