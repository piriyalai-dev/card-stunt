import re

from fastapi.routing import APIRoute

from core.activity import activity_scope, activity_snapshot, note_activity, record_audit_activity, sanitize_activity
from main import app
from services.ops_activity import capture_request, is_quiet_request
from services.ops_activity_labels import AUDIT_ACTIONS, ROUTES, audit_label, route_label


def _app_routes():
    routes = set()
    for route in app.routes:
        if not isinstance(route, APIRoute) or not route.path.startswith("/api/"):
            continue
        if route.path.startswith(("/api/v1/ops/", "/api/v1/internal/ops/")):
            continue
        for method in route.methods:
            if method in ("HEAD", "OPTIONS"):
                continue
            routes.add((method, route.path))
    return routes


def test_every_api_route_has_specific_thai_activity_label():
    routes = _app_routes()
    assert routes
    missing = sorted(f"{method} {path}" for method, path in routes if f"{method} {path}" not in ROUTES)
    assert missing == []
    for method, path in routes:
        key = f"{method} {path}"
        params = {name: "9" for name in re.findall(r"\{(\w+)(?::[^}]+)?\}", path)}
        label = route_label(key, params)
        assert label, key
        assert "{" not in label and "}" not in label, (key, label)
        assert "· ระบบ" not in label
        assert re.search(r"[ก-๙]", label), (key, label)
        template_params = set(re.findall(r"\{(\w+)(?::[^}]+)?\}", ROUTES[key]))
        assert template_params <= set(params), (key, template_params)


def test_audit_templates_render_without_placeholders():
    for action in AUDIT_ACTIONS:
        label = audit_label({
            "action": action, "entity_type": "event", "entity_id": 12,
            "old": {"name": "ชื่อเดิม"},
            "new": {"name": "ชื่อใหม่", "scope": "room", "count": 3, "format": "pdf"},
        })
        assert label, action
        assert "{" not in label and "}" not in label, (action, label)
        assert "· ระบบ" not in label


def test_note_activity_beats_audit_and_sanitizes():
    with activity_scope():
        record_audit_activity(
            "stunts", "CREATE_STUNT", "stunt", 7, old_values={}, new_values={"code": "A1"},
        )
        note_activity('สร้างภาพแปรอักษร "อักษรชมพู"\n\tในงาน #5 ')
        snapshot = activity_snapshot()
        assert snapshot["explicit"] == 'สร้างภาพแปรอักษร "อักษรชมพู" ในงาน #5'
        assert "\n" not in snapshot["explicit"]
    assert activity_snapshot() is None
    assert sanitize_activity("a\x00b\u200bc") == "a b c"


def test_capture_request_uses_note_path_params_and_audit_fallbacks():
    calls = []

    class Writer:
        write = True

        def record(self, *args):
            calls.append(args)

    def make_request(method, path, route_template, params=None):
        return type("Req", (), {
            "app": type("App", (), {"state": type("State", (), {"ops_activity": Writer()})()})(),
            "url": type("Url", (), {"path": path})(),
            "method": method,
            "scope": {"route": type("Route", (), {"path": route_template})(), "path_params": params or {}},
            "state": type("ReqState", (), {})(),
        })()

    with activity_scope():
        note_activity('แก้ไขงานสนาม "งานกีฬาสี 2569"')
        capture_request(make_request("PATCH", "/api/v1/events/5", "/api/v1/events/{event_id}", {"event_id": 5}), 200)
    assert calls[-1][4] == 'แก้ไขงานสนาม "งานกีฬาสี 2569"'

    with activity_scope():
        capture_request(make_request("GET", "/api/v1/stunts/15", "/api/v1/stunts/{stunt_id}", {"stunt_id": 15}), 200)
    assert calls[-1][4] == "เปิดดูภาพแปรอักษร #15"

    with activity_scope():
        record_audit_activity(
            "stunts", "CREATE_STUNT", "stunt", 9, old_values={}, new_values={"code": "A9"},
        )
        capture_request(make_request("POST", "/api/v1/events/5/stunts", "/api/v1/events/{event_id}/stunts", {"event_id": 5}), 201)
    assert calls[-1][4] == 'สร้างภาพแปรอักษร "A9"'
    assert is_quiet_request("OPTIONS", "/api/v1/events/5/stunts") is True
    assert is_quiet_request("GET", "/api/v1/events/5/field/snapshot") is True
    assert is_quiet_request("POST", "/api/v1/events/5/presence/pulse") is True
    assert is_quiet_request("GET", "/api/v1/events/5/stunts") is False
    assert is_quiet_request("POST", "/api/v1/events/5/stunts") is False
