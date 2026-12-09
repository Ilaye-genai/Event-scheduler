from eventmind.places import build_query, groups_for, haversine_km, parse_venues


def test_event_type_selects_relevant_venue_groups():
    assert groups_for("Tech conference") == ["venue", "dining"]
    assert groups_for("Outdoor festival") == ["outdoor", "venue", "dining"]


def test_haversine_distance_is_zero_for_same_point():
    assert haversine_km(4.8, 7.0, 4.8, 7.0) == 0


def test_build_query_requests_named_places_and_expected_tags():
    query = build_query(4.8, 7.0, 3000, ["venue", "dining"])
    assert "[out:json]" in query
    assert '["name"]' in query
    assert "conference_centre" in query
    assert "restaurant" in query


def test_parse_venues_extracts_named_venue_and_distance():
    elements = [{
        "type": "node", "id": 123, "lat": 4.801, "lon": 7.001,
        "tags": {"name": "Example Hall", "amenity": "events_venue"},
    }]
    venues = parse_venues(elements, 4.8, 7.0, ["venue"])
    assert len(venues) == 1
    assert venues[0]["name"] == "Example Hall"
    assert venues[0]["id"] == "node123"
    assert venues[0]["distance_km"] > 0
