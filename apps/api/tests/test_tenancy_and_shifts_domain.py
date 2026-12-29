"""Pure-Python domain tests for scope grants, circular Geofences, and ShiftStatus state machine."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta

import pytest

from shiftpulse_api.slices.identity.domain import (
    ScopeGrant,
    is_client_tenant_in_scope,
    is_work_site_in_scope,
    validate_scope_grant_hierarchy,
)
from shiftpulse_api.slices.shifts.domain import (
    ShiftClaimError,
    ShiftStatus,
    ShiftTransitionError,
    ShiftVersionConflictError,
    ShiftWindowError,
    can_transition_shift,
    check_optimistic_version,
    validate_shift_claim,
    validate_shift_transition,
    validate_shift_window,
)
from shiftpulse_api.slices.tenancy.domain import (
    Geofence,
    GeofenceValidationError,
    haversine_distance_meters,
    is_within_geofence,
)


def test_scope_grant_wildcards_within_parent_tier() -> None:
    tenant_a = uuid.uuid4()
    tenant_b = uuid.uuid4()
    site_a1 = uuid.uuid4()
    site_a2 = uuid.uuid4()
    site_b1 = uuid.uuid4()

    # Empty grants deny everything
    assert not is_client_tenant_in_scope((), tenant_a)
    assert not is_work_site_in_scope((), tenant_a, site_a1)

    # Org-wide wildcard (NULL, NULL) allows any client tenant and any work site
    org_wildcard = (ScopeGrant(client_tenant_id=None, work_site_id=None),)
    assert is_client_tenant_in_scope(org_wildcard, tenant_a)
    assert is_work_site_in_scope(org_wildcard, tenant_b, site_b1)

    # Client-tenant wildcard (tenant_a, NULL) allows all sites under tenant_a, not tenant_b
    tenant_wildcard = (ScopeGrant(client_tenant_id=tenant_a, work_site_id=None),)
    assert is_client_tenant_in_scope(tenant_wildcard, tenant_a)
    assert not is_client_tenant_in_scope(tenant_wildcard, tenant_b)
    assert is_work_site_in_scope(tenant_wildcard, tenant_a, site_a1)
    assert is_work_site_in_scope(tenant_wildcard, tenant_a, site_a2)
    assert not is_work_site_in_scope(tenant_wildcard, tenant_b, site_b1)

    # Site-specific grant (tenant_a, site_a1) allows only site_a1, not sibling site_a2
    site_specific = (ScopeGrant(client_tenant_id=tenant_a, work_site_id=site_a1),)
    assert is_client_tenant_in_scope(site_specific, tenant_a)
    assert not is_client_tenant_in_scope(site_specific, tenant_b)
    assert is_work_site_in_scope(site_specific, tenant_a, site_a1)
    assert not is_work_site_in_scope(site_specific, tenant_a, site_a2)


def test_scope_grant_rejects_work_site_without_client_tenant() -> None:
    with pytest.raises(ValueError, match="client_tenant_id"):
        validate_scope_grant_hierarchy(client_tenant_id=None, work_site_id=uuid.uuid4())


def test_geofence_validation_and_haversine_distance() -> None:
    site = Geofence(latitude=12.9716, longitude=77.5946, radius_meters=150)

    # Same coordinates -> 0 meters, inside geofence
    assert haversine_distance_meters(12.9716, 77.5946, 12.9716, 77.5946) == pytest.approx(0.0)
    assert is_within_geofence(site, latitude=12.9716, longitude=77.5946)

    # ~111 meters north (0.001 deg latitude) -> inside 150m radius
    dist_near = haversine_distance_meters(12.9716, 77.5946, 12.9726, 77.5946)
    assert 105.0 <= dist_near <= 115.0
    assert is_within_geofence(site, latitude=12.9726, longitude=77.5946)

    # ~556 meters north (0.005 deg latitude) -> outside 150m radius
    assert not is_within_geofence(site, latitude=12.9766, longitude=77.5946)

    # Invalid bounds rejected
    with pytest.raises(GeofenceValidationError):
        Geofence(latitude=91.0, longitude=0.0, radius_meters=100)
    with pytest.raises(GeofenceValidationError):
        Geofence(latitude=0.0, longitude=-181.0, radius_meters=100)
    with pytest.raises(GeofenceValidationError):
        Geofence(latitude=0.0, longitude=0.0, radius_meters=0)


def test_shift_status_phase1_transitions_and_guards() -> None:
    # Canonical 11 states
    assert len(ShiftStatus) == 11

    # Phase 1 valid transitions
    assert can_transition_shift(ShiftStatus.DRAFT, ShiftStatus.PUBLISHED)
    assert can_transition_shift(ShiftStatus.DRAFT, ShiftStatus.ASSIGNED)
    assert can_transition_shift(ShiftStatus.PUBLISHED, ShiftStatus.ASSIGNED)
    assert can_transition_shift(ShiftStatus.ASSIGNED, ShiftStatus.IN_PROGRESS)
    assert can_transition_shift(ShiftStatus.IN_PROGRESS, ShiftStatus.COMPLETED)
    assert can_transition_shift(ShiftStatus.COMPLETED, ShiftStatus.APPROVED)
    assert can_transition_shift(ShiftStatus.COMPLETED, ShiftStatus.EXCEPTION_REVIEW)
    assert can_transition_shift(ShiftStatus.EXCEPTION_REVIEW, ShiftStatus.APPROVED)

    # Invalid transitions rejected
    assert not can_transition_shift(ShiftStatus.DRAFT, ShiftStatus.COMPLETED)
    assert not can_transition_shift(ShiftStatus.ASSIGNED, ShiftStatus.DRAFT)
    assert not can_transition_shift(ShiftStatus.APPROVED, ShiftStatus.PUBLISHED)

    with pytest.raises(ShiftTransitionError):
        validate_shift_transition(ShiftStatus.DRAFT, ShiftStatus.IN_PROGRESS)


def test_shift_window_claim_and_optimistic_version_rules() -> None:
    now = datetime.now(UTC)
    validate_shift_window(now, now + timedelta(hours=8))

    with pytest.raises(ShiftWindowError):
        validate_shift_window(now, now)
    with pytest.raises(ShiftWindowError):
        validate_shift_window(now, now - timedelta(minutes=1))

    # Claimable only when PUBLISHED and unassigned
    validate_shift_claim(ShiftStatus.PUBLISHED, None)
    with pytest.raises(ShiftClaimError):
        validate_shift_claim(ShiftStatus.DRAFT, None)
    with pytest.raises(ShiftClaimError):
        validate_shift_claim(ShiftStatus.ASSIGNED, uuid.uuid4())
    with pytest.raises(ShiftClaimError):
        validate_shift_claim(ShiftStatus.PUBLISHED, uuid.uuid4())

    # Optimistic locking check
    check_optimistic_version(current_version=3, expected_version=3)
    with pytest.raises(ShiftVersionConflictError):
        check_optimistic_version(current_version=4, expected_version=3)
