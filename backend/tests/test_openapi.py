"""Swagger phải khớp với API thật: nhóm, tên, ổ khóa đăng nhập, mã lỗi, header bắt buộc."""
import inspect

import pytest

from app.api.main import PREFIX, PUBLIC_PATHS, r
from app.api.openapi import TAGS


@pytest.fixture(scope="module")
def spec(client):
    return client.get(f"{PREFIX}/openapi.json").json()


def _ops(spec):
    return {(m.upper(), p): o for p, ms in spec["paths"].items() for m, o in ms.items()}


def test_every_endpoint_has_one_known_group_and_a_name(spec):
    ops, names = _ops(spec), [t["name"] for t in TAGS]
    assert [t["name"] for t in spec["tags"]] == names
    assert all(len(o["tags"]) == 1 and o["tags"][0] in names for o in ops.values())
    assert {o["tags"][0] for o in ops.values()} == set(names)
    assert len({o["summary"] for o in ops.values()}) == len(ops)


def test_lock_icon_matches_what_really_needs_login(client, spec):
    for (method, path), o in _ops(spec).items():
        locked = path not in PUBLIC_PATHS
        assert bool(o.get("security")) == locked, path
        assert ("401" in o["responses"]) == (locked or path.endswith("/login")), path
        if locked:
            url = path.replace("{agent}", "advisor").replace("{", "").replace("}", "")
            assert client.request(method, url).status_code == 401, path


def test_errors_are_described_as_problem_details(spec):
    for key, o in _ops(spec).items():
        for code, resp in o["responses"].items():
            if code[0] in "45":
                assert resp["content"]["application/problem+json"]["schema"]["$ref"].endswith("/Problem"), (key, code)
                assert list(resp["content"]) == ["application/problem+json"], (key, code)
    assert "Problem" in spec["components"]["schemas"]


def test_idempotency_header_is_shown_exactly_where_it_is_required(spec):
    ops = _ops(spec)
    for route in r.routes:
        needs = "idempotent(" in inspect.getsource(route.endpoint)
        o = ops[(next(iter(route.methods)), route.path)]
        shown = [x for x in o.get("parameters", []) if x["name"] == "Idempotency-Key"]
        assert bool(shown) == needs and all(x["required"] for x in shown), route.path


def test_prefilled_bodies_are_valid(spec):
    from app.api import main
    for name, s in spec["components"]["schemas"].items():
        for body in s.get("examples", []):
            getattr(main, name).model_validate(body)
