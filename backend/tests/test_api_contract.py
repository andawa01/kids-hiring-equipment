"""API-1 ... API-15, PERF-2: pagination, errors, caching, versioning, health."""

from sqlalchemy import event

from app.core.database import engine
from tests.conftest import API, book, make_equipment


def test_every_list_is_paginated(client, admin_headers):
    for i in range(5):
        make_equipment(client, admin_headers, f"Item {i}", 1000 + i * 100)
    page = client.get(f"{API}/equipment", params={"limit": 2, "offset": 2}).json()
    assert set(page) == {"items", "total", "limit", "offset"} and len(page["items"]) == 2 and page["total"] == 5
    assert [e["name"] for e in page["items"]] == ["Item 2", "Item 3"]
    assert client.get(f"{API}/equipment", params={"offset": 10}).json()["items"] == []
    for bad in ({"limit": 0}, {"limit": 201}, {"offset": -1}):
        r = client.get(f"{API}/equipment", params=bad)
        assert r.status_code == 422 and r.json()["code"] == "validation_error"
    for path in ("equipment", "packages", "offers", "transport"):
        assert set(client.get(f"{API}/{path}").json()) == {"items", "total", "limit", "offset"}
    for path in ("equipment", "packages", "offers", "transport", "bookings", "blackout-dates", "audit-log", "admins"):
        assert "items" in client.get(f"{API}/admin/{path}", headers=admin_headers).json(), path


def test_search_filter_and_sort(client, admin_headers):
    make_equipment(client, admin_headers, "Red Castle", 3000, category="Castles", description="giant red bouncer")
    make_equipment(client, admin_headers, "Blue Slide", 4500, category="Slides")
    make_equipment(client, admin_headers, "Cheap Pit", 500, category="Soft Play")
    names = lambda **p: [e["name"] for e in client.get(f"{API}/equipment", params=p).json()["items"]]  # noqa: E731
    assert names(q="bouncer") == ["Red Castle"] and names(category="Slides") == ["Blue Slide"]
    assert names(sort="price_desc") == ["Blue Slide", "Red Castle", "Cheap Pit"] and names(sort="price_asc")[0] == "Cheap Pit"  # noqa: E501
    assert names(min_price=1000, max_price=4000) == ["Red Castle"]
    assert client.get(f"{API}/equipment", params={"sort": "nonsense"}).status_code == 422
    client.patch(f"{API}/admin/equipment/1", headers=admin_headers, json={"is_active": False})
    assert (
        "Red Castle" not in names()
        and client.get(f"{API}/admin/equipment", headers=admin_headers, params={"active": "false"}).json()["total"] == 1
    )


def test_sort_order_curates_default_listing(client, admin_headers):
    make_equipment(client, admin_headers, "Zulu Castle", 1000, sort_order=20)
    make_equipment(client, admin_headers, "Alpha Slide", 1000, sort_order=10)
    make_equipment(client, admin_headers, "Mike Pit", 1000, sort_order=30)
    names = lambda **p: [e["name"] for e in client.get(f"{API}/equipment", params=p).json()["items"]]  # noqa: E731
    assert names() == ["Alpha Slide", "Zulu Castle", "Mike Pit"]
    assert names(sort="name") == ["Alpha Slide", "Mike Pit", "Zulu Castle"]
    castle = client.get(f"{API}/equipment", params={"q": "Zulu"}).json()["items"][0]
    client.patch(f"{API}/admin/equipment/{castle['id']}", headers=admin_headers, json={"sort_order": 5})
    assert names()[0] == "Zulu Castle"

    items = [{"equipment_id": castle["id"], "quantity": 1}]
    for name, order in (("Zulu Party", 1), ("Alpha Party", 5)):
        r = client.post(
            f"{API}/admin/packages",
            headers=admin_headers,
            json={"name": name, "age_category": "kids", "price": 1000, "items": items, "sort_order": order},
        )
        assert r.status_code == 201 and r.json()["sort_order"] == order
    assert [p["name"] for p in client.get(f"{API}/packages").json()["items"]] == ["Zulu Party", "Alpha Party"]

    for name, order, kind in (("Zulu Boda", 1, "boda"), ("Alpha Driver", 5, "driver")):
        r = client.post(
            f"{API}/admin/transport",
            headers=admin_headers,
            json={"name": name, "kind": kind, "phone": "0700111222", "sort_order": order},
        )
        assert r.status_code == 201
    assert [t["name"] for t in client.get(f"{API}/transport").json()["items"]] == ["Zulu Boda", "Alpha Driver"]


def test_patch_and_put_both_update(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    assert (
        client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"price_per_day": 4000}).json()[
            "price_per_day"
        ]
        == 4000
    )
    assert (
        client.put(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"price_per_day": 4100}).json()[
            "price_per_day"
        ]
        == 4100
    )
    spec = client.get("/openapi.json").json()["paths"][f"{API}/admin/equipment/{{equipment_id}}"]
    assert "patch" in spec and "put" not in spec  # PATCH is the documented verb, PUT stays as an alias


def test_one_error_shape_everywhere(client, admin_headers):
    for r in (
        client.get(f"{API}/nope"),
        client.get(f"{API}/equipment/9999"),
        client.get(f"{API}/admin/bookings"),
        client.delete(f"{API}/equipment"),
        client.post(f"{API}/bookings", json={}),
    ):
        body = r.json()
        assert {"detail", "code", "request_id"} <= set(body), r.url
        assert body["request_id"] == r.headers["x-request-id"]
    v = client.post(f"{API}/bookings", json={"items": []}).json()
    assert v["code"] == "validation_error" and v["errors"] and {"field", "message"} <= set(v["errors"][0])
    assert client.delete(f"{API}/equipment").json()["code"] == "method_not_allowed"


def test_unexpected_crashes_still_return_json_with_a_request_id(client, monkeypatch):
    def boom(db):
        raise RuntimeError("secret internal detail")

    monkeypatch.setattr("app.services.site_settings.public_view", boom)
    r = client.get(f"{API}/settings")
    assert r.status_code == 500 and r.json()["code"] == "internal_error" and r.json()["request_id"]
    assert "secret internal detail" not in r.text  # nothing leaks


def test_catalogue_is_cacheable_but_live_data_is_not(client, admin_headers):
    eq = make_equipment(client, admin_headers)
    first = client.get(f"{API}/equipment")
    assert first.headers["etag"] and "max-age" in first.headers["cache-control"]
    again = client.get(f"{API}/equipment", headers={"If-None-Match": first.headers["etag"]})
    assert again.status_code == 304 and again.content == b""
    client.patch(f"{API}/admin/equipment/{eq['id']}", headers=admin_headers, json={"price_per_day": 1})
    changed = client.get(f"{API}/equipment", headers={"If-None-Match": first.headers["etag"]})
    assert changed.status_code == 200 and changed.headers["etag"] != first.headers["etag"]
    avail = client.get(f"{API}/equipment/{eq['id']}/availability")
    assert "etag" not in avail.headers  # availability changes every booking: never cached
    assert "etag" not in client.get(f"{API}/admin/equipment", headers=admin_headers).headers


def test_created_resources_return_a_location_header(client, admin_headers):
    r = client.post(f"{API}/admin/equipment", headers=admin_headers, json={"name": "X", "price_per_day": 1})
    assert r.status_code == 201 and r.headers["location"] == f"{API}/admin/equipment/{r.json()['id']}"
    assert client.get(r.headers["location"], headers=admin_headers).status_code == 200


def test_old_api_prefix_still_works_but_is_marked_deprecated(client):
    old, new = client.get("/api/equipment"), client.get(f"{API}/equipment")
    assert old.status_code == new.status_code == 200 and old.json() == new.json()
    assert (
        old.headers["deprecation"] == "true"
        and "successor-version" in old.headers["link"]
        and f"{API}/equipment" in old.headers["link"]
    )
    assert "deprecation" not in new.headers
    assert not [p for p in client.get("/openapi.json").json()["paths"] if p.startswith("/api/") and not p.startswith(API)]  # noqa: E501


def test_health_and_readiness(client, monkeypatch):
    assert client.get("/health").json()["status"] == "ok"
    ready = client.get("/health/ready")
    assert ready.status_code == 200 and ready.json()["database"] == "up"

    def down(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(engine, "connect", down)
    r = client.get("/health/ready")
    assert r.status_code == 503 and r.json()["status"] == "unavailable"
    assert client.get("/health").status_code == 200  # the process itself is still alive


def test_openapi_is_documented(client):
    spec = client.get("/openapi.json").json()
    assert {t["name"] for t in spec["tags"]} >= {"bookings", "equipment", "auth", "admin: bookings"}
    assert all(op.get("summary") or op.get("description") for path in spec["paths"].values() for op in path.values())
    assert sum(len(p) for p in spec["paths"].values()) >= 70


def test_money_is_a_json_number(client, admin_headers):
    eq = make_equipment(client, admin_headers, price=1234.5)
    assert client.get(f"{API}/equipment/{eq['id']}").json()["price_per_day"] == 1234.5
    ref = book(client, eq["id"], 1).json()
    assert isinstance(ref["total_amount"], (int, float)) and not isinstance(ref["total_amount"], bool)


def test_admin_booking_list_uses_a_constant_number_of_queries(client, admin_headers):
    eq = make_equipment(client, admin_headers, units=60)
    counter = {"n": 0}

    def count(conn, cursor, statement, parameters, context, executemany):
        counter["n"] += 1

    event.listen(engine, "before_cursor_execute", count)
    try:

        def queries_for_list():
            counter["n"] = 0
            assert client.get(f"{API}/admin/bookings", headers=admin_headers, params={"limit": 100}).status_code == 200
            return counter["n"]

        for i in range(3):
            book(client, eq["id"], 1, phone=f"07000000{i:02d}")
        few = queries_for_list()
        for i in range(3, 30):
            book(client, eq["id"], 1, phone=f"07000000{i:02d}")
        many = queries_for_list()
    finally:
        event.remove(engine, "before_cursor_execute", count)
    assert many == few, f"query count grew with the data: {few} -> {many}"  # no N+1 (API-2)
