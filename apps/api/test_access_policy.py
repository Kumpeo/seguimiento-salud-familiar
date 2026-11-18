from datetime import UTC, datetime, timedelta

import pytest

from access_policy import Action, Grant, Patient, allows

NOW = datetime(2026, 11, 17, tzinfo=UTC)
ADULT = Patient("p1", "home", is_minor=False, owner_id="adult-a")
CHILD = Patient("p2", "home", is_minor=True)


def grant(patient, scopes, *, start=NOW, end=NOW + timedelta(hours=1), revoked=False):
    return Grant("adult-b", patient.id, frozenset(scopes), start, end, revoked)


@pytest.mark.parametrize("action", list(Action))
def test_owner_access_is_limited_to_own_family(action):
    assert allows("adult-a", "home", ADULT, action, (), NOW)
    assert not allows("adult-a", "outside", ADULT, action, (), NOW)
    assert not allows("adult-b", "home", ADULT, action, (), NOW)


@pytest.mark.parametrize("action", list(Action))
def test_adult_delegation_only_allows_read(action):
    grants = (grant(ADULT, Action),)
    assert allows("adult-b", "home", ADULT, action, grants, NOW) == (action == Action.READ)


def test_representation_requires_matching_scope_and_patient():
    grants = (grant(CHILD, [Action.READ]),)
    assert allows("adult-b", "home", CHILD, Action.READ, grants, NOW)
    assert not allows("adult-b", "home", CHILD, Action.WRITE, grants, NOW)
    assert not allows("adult-a", "home", CHILD, Action.READ, grants, NOW)
    assert not allows("adult-b", "home", ADULT, Action.READ, grants, NOW)
    assert not allows("adult-b", "outside", CHILD, Action.READ, grants, NOW)


@pytest.mark.parametrize(
    "representation",
    [
        grant(CHILD, [Action.READ], start=NOW + timedelta(minutes=1)),
        grant(CHILD, [Action.READ], start=NOW - timedelta(hours=1), end=NOW),
        grant(CHILD, [Action.READ], revoked=True),
    ],
)
def test_inactive_representation_denies_access(representation):
    assert not allows("adult-b", "home", CHILD, Action.READ, (representation,), NOW)
