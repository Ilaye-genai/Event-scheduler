"""Deterministic date, budget and quality checks around LLM-generated drafts."""
from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from typing import Any

from .config import local_today

CENT = Decimal("0.01")


def as_event_date(inp: dict[str, Any]) -> date:
    value = inp.get("event_date", inp.get("date"))
    if value is None:
        raise KeyError("event_date")
    return value if isinstance(value, date) else date.fromisoformat(str(value))


def as_budget(inp: dict[str, Any]) -> Decimal:
    return Decimal(str(inp["budget"])).quantize(CENT, rounding=ROUND_HALF_UP)


def available_lead_days(inp: dict[str, Any]) -> int:
    return max(1, min(180, (as_event_date(inp) - local_today()).days))


def _cents(value: Decimal) -> int:
    return int((value * 100).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _is_contingency(category: str) -> bool:
    lowered = category.casefold()
    return "contingency" in lowered or "reserve" in lowered


def normalize_budget(lines: list[dict[str, Any]], total_budget: Decimal) -> list[dict[str, Any]]:
    """Convert percentage proposals into cent-exact allocations that sum to the budget.

    The model suggests relative shares; this function performs the arithmetic. A
    contingency allocation is guaranteed and the final allocation keeps it between
    5% and 15% (subject only to cent rounding for extremely small budgets).
    """
    prepared: list[dict[str, Any]] = []
    for line in lines:
        category = str(line.get("category", "Other costs")).strip() or "Other costs"
        try:
            share = Decimal(str(line.get("share_percent", 0)))
        except Exception:
            share = Decimal("0")
        if share <= 0:
            continue
        prepared.append({
            "category": category,
            "weight": share,
            "notes": str(line.get("notes", "Planning estimate; confirm before booking.")),
        })

    # Merge duplicate labels and merge differently named reserve labels into one line.
    deduped: list[dict[str, Any]] = []
    by_category: dict[str, int] = {}
    for line in prepared:
        key = "contingency" if _is_contingency(line["category"]) else line["category"].casefold()
        if key in by_category:
            existing = deduped[by_category[key]]
            existing["weight"] += line["weight"]
            if line["notes"] and line["notes"] not in existing["notes"]:
                existing["notes"] += " " + line["notes"]
        else:
            if key == "contingency":
                line["category"] = "Contingency reserve"
            by_category[key] = len(deduped)
            deduped.append(line)

    contingency = next((line for line in deduped if _is_contingency(line["category"])), None)
    if contingency is None:
        reserve_percent = Decimal("10")
        contingency = {
            "category": "Contingency reserve",
            "weight": reserve_percent,
            "notes": "Hold this reserve for unexpected costs; release it only when needed.",
        }
        deduped.append(contingency)
    else:
        reserve_percent = min(Decimal("15"), max(Decimal("5"), contingency["weight"]))
        contingency["category"] = "Contingency reserve"
        contingency["weight"] = reserve_percent

    other_lines = [line for line in deduped if line is not contingency]
    if not other_lines:
        other_lines.append({
            "category": "Other event costs",
            "weight": Decimal("1"),
            "notes": "Allocate to the event-specific costs that still need confirmation.",
        })

    if len(other_lines) > 11:
        other_lines.sort(key=lambda item: item["weight"], reverse=True)
        other_lines = other_lines[:11]

    other_weight_total = sum((line["weight"] for line in other_lines), Decimal("0"))
    if other_weight_total <= 0:
        other_weight_total = Decimal(len(other_lines))
        for line in other_lines:
            line["weight"] = Decimal("1")

    # Fix the reserve first, then distribute the remaining percentage among all other lines.
    remaining_percent = Decimal("100") - reserve_percent
    for line in other_lines:
        line["weight"] = remaining_percent * line["weight"] / other_weight_total
    deduped = other_lines + [contingency]

    total_weight = sum((line["weight"] for line in deduped), Decimal("0"))
    total_cents = _cents(total_budget)
    if total_cents <= 0:
        raise ValueError("Budget must be at least one minor currency unit.")
    exact_shares = [Decimal(total_cents) * line["weight"] / total_weight for line in deduped]
    allocated = [int(value.to_integral_value(rounding=ROUND_FLOOR)) for value in exact_shares]
    remainder = total_cents - sum(allocated)
    order = sorted(
        range(len(exact_shares)),
        key=lambda index: exact_shares[index] - Decimal(allocated[index]),
        reverse=True,
    )
    for index in order[:remainder]:
        allocated[index] += 1

    normalized: list[dict[str, Any]] = []
    for line, cents in zip(deduped, allocated):
        amount = (Decimal(cents) / 100).quantize(CENT)
        normalized.append({
            "category": line["category"],
            "amount": float(amount),
            "share_percent": round(float(Decimal(cents) / Decimal(total_cents) * 100), 2),
            "notes": line["notes"],
        })
    return normalized


def enrich_schedule(data: dict[str, Any], inp: dict[str, Any]) -> dict[str, Any]:
    event_day = as_event_date(inp)
    enriched = []
    for item in data.get("items", []):
        offset = int(item.get("day_offset", 0))
        enriched.append({**item, "date": (event_day + timedelta(days=offset)).isoformat()})
    enriched.sort(key=lambda item: item["date"])
    return {**data, "items": enriched}


def enrich_checklist(data: dict[str, Any], inp: dict[str, Any]) -> dict[str, Any]:
    event_day = as_event_date(inp)
    enriched = []
    for item in data.get("items", []):
        offset = int(item.get("due_offset_days", 0))
        enriched.append({**item, "due": (event_day + timedelta(days=offset)).isoformat()})
    enriched.sort(key=lambda item: (item["due"], {"high": 0, "medium": 1, "low": 2}.get(item.get("priority"), 3)))
    return {**data, "items": enriched}


def hard_checks(deliverable: str, data: dict[str, Any], inp: dict[str, Any]) -> list[str]:
    """Checks facts and arithmetic without asking a language model to do math."""
    issues: list[str] = []
    max_lead = available_lead_days(inp)

    if deliverable == "schedule":
        items = data.get("items", [])
        if len(items) < 8:
            issues.append(f"The schedule has {len(items)} items; include at least 8 useful milestones and run-of-show entries.")
        before = [item for item in items if int(item.get("day_offset", 0)) < 0]
        event_day = [item for item in items if int(item.get("day_offset", 0)) == 0]
        after = [item for item in items if int(item.get("day_offset", 0)) > 0]
        if len(before) < 2:
            issues.append("Add at least 2 pre-event planning milestones.")
        if len(event_day) < 3:
            issues.append("The event-day run of show needs at least 3 timed or sequenced entries.")
        if not after:
            issues.append("Add a post-event closeout or follow-up milestone.")
        for item in items:
            offset = int(item.get("day_offset", 0))
            if offset < -max_lead or offset > 7:
                issues.append(f"'{item.get('title', 'A schedule item')}' falls outside the practical planning window.")
                break
            if not str(item.get("owner", "")).strip():
                issues.append(f"'{item.get('title', 'A schedule item')}' needs a named role or owner.")
                break

    elif deliverable == "budget":
        lines = data.get("lines", [])
        if len(lines) < 4:
            issues.append("The budget needs at least 4 distinct cost categories, including contingency.")
        try:
            total = sum((Decimal(str(line.get("amount", 0))) for line in lines), Decimal("0")).quantize(CENT)
        except Exception:
            total = Decimal("-1")
        expected = as_budget(inp)
        if total != expected:
            issues.append(f"Budget allocations total {total:,.2f}, but the event budget is {expected:,.2f} {inp['currency']}.")
        if any(Decimal(str(line.get("amount", 0))) <= 0 for line in lines):
            issues.append("Every budget category must have a positive allocation.")
        contingency = [line for line in lines if _is_contingency(str(line.get("category", "")))]
        if not contingency:
            issues.append("Add a contingency reserve for unexpected costs.")
        else:
            reserve_share = sum(Decimal(str(line.get("share_percent", 0))) for line in contingency)
            if reserve_share < 5 or reserve_share > 15:
                issues.append("The contingency reserve should remain between 5% and 15% of the budget.")

    elif deliverable == "checklist":
        items = data.get("items", [])
        if len(items) < 8:
            issues.append(f"The checklist has {len(items)} tasks; include at least 8 actionable tasks.")
        has_high_priority = any(item.get("priority") == "high" for item in items)
        if items and not has_high_priority:
            issues.append("Mark the most time-sensitive or high-risk tasks as high priority.")
        today = local_today()
        event_day = as_event_date(inp)
        for item in items:
            due_value = item.get("due")
            try:
                due = date.fromisoformat(str(due_value))
            except (TypeError, ValueError):
                issues.append(f"'{item.get('task', 'A checklist task')}' has an invalid due date.")
                continue
            if due < today:
                issues.append(f"'{item.get('task', 'A checklist task')}' is due in the past ({due.isoformat()}).")
                break
            if due > event_day:
                issues.append(f"'{item.get('task', 'A checklist task')}' is due after the event ({due.isoformat()}).")
                break
            offset = int(item.get("due_offset_days", 0))
            if offset < -max_lead or offset > 0:
                issues.append(f"'{item.get('task', 'A checklist task')}' is outside the available pre-event planning window.")
                break

    return issues
