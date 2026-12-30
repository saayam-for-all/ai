from services.id_handling import (
    ADMIN, BENEFICIARY, STEWARD, SUPER_ADMIN, VOLUNTEER,
    PersonRecord, RateLimiter, RequestRecord, classify_token, handle_ids,
)

R_OWN = "REQ-00-000-001-0042"
R_MANAGED = "REQ-00-000-001-0043"
R_OPEN_OTHER = "REQ-00-000-002-0050"
R_RESOLVED_OTHER = "REQ-00-000-002-0051"
R_DELETED = "REQ-00-000-002-0052"

ME = "SID-00-000-001-042"
OTHER_VOL = "SID-00-000-001-043"
OTHER_BEN = "SID-00-000-001-044"


class FakeStore:
    requests = {
        R_OWN: RequestRecord(R_OWN, "CREATED"),
        R_MANAGED: RequestRecord(R_MANAGED, "IN_PROGRESS"),
        R_OPEN_OTHER: RequestRecord(R_OPEN_OTHER, "MATCHING_VOLUNTEER"),
        R_RESOLVED_OTHER: RequestRecord(R_RESOLVED_OTHER, "RESOLVED"),
        R_DELETED: RequestRecord(R_DELETED, "DELETED"),
    }
    people = {
        ME: PersonRecord(ME, VOLUNTEER),
        OTHER_VOL: PersonRecord(OTHER_VOL, VOLUNTEER),
        OTHER_BEN: PersonRecord(OTHER_BEN, BENEFICIARY),
    }

    def get_request(self, rid): return self.requests.get(rid)
    def get_person(self, sid): return self.people.get(sid)
    def own_request_ids(self, user): return {R_OWN} if user == ME else set()
    def managed_request_ids(self, user): return {R_MANAGED} if user == ME else set()
    def all_request_ids(self): return {i for i, r in self.requests.items() if r.status != "DELETED"}
    def volunteer_sids(self): return {s for s, p in self.people.items() if p.role == VOLUNTEER}
    def all_sids(self): return set(self.people)


def run(text, role, user=ME, limiter=None):
    return handle_ids(text.lower(), user, role, FakeStore(), limiter or RateLimiter())


# --- classification ---

def test_classify_tokens():
    assert classify_token("req-00-000-001-0042") == "request"
    assert classify_token("sid-00-000-001-042") == "sid"
    assert classify_token("0042") == "partial"
    assert classify_token("042") is None        # under 4 digits
    assert classify_token("clothes") is None


# --- full request IDs ---

def test_own_request_opens_in_full():
    r = run(R_OWN, BENEFICIARY)
    assert r.open_record.id == R_OWN and r.view == "full"


def test_managed_request_opens_for_volunteer_only():
    assert run(R_MANAGED, VOLUNTEER).view == "full"
    assert run(R_MANAGED, BENEFICIARY).view == "summary"  # open, so summary


def test_others_open_request_is_summary():
    assert run(R_OPEN_OTHER, BENEFICIARY).view == "summary"


def test_others_resolved_request_is_not_found_below_steward():
    r = run(R_RESOLVED_OTHER, VOLUNTEER)
    assert r.open_record is None and r.id_matches == []
    assert run(R_RESOLVED_OTHER, STEWARD).view == "full"


def test_deleted_never_shows():
    for role in (BENEFICIARY, VOLUNTEER, STEWARD, ADMIN, SUPER_ADMIN):
        assert run(R_DELETED, role).open_record is None


def test_unknown_id_is_not_found():
    assert run("REQ-99-999-999-9999", ADMIN).open_record is None


# --- full SIDs ---

def test_sid_visibility_by_role():
    assert run(OTHER_VOL, BENEFICIARY).open_record is None
    assert run(OTHER_VOL, VOLUNTEER).view == "public"
    assert run(OTHER_BEN, VOLUNTEER).open_record is None
    assert run(OTHER_VOL, STEWARD).view == "full"
    assert run(OTHER_BEN, STEWARD).open_record is None
    assert run(OTHER_BEN, ADMIN).view == "full"


# --- partial IDs ---

def test_partial_id_beneficiary_only_own():
    assert run("0042", BENEFICIARY).id_matches == [R_OWN]
    assert run("0050", BENEFICIARY).id_matches == []  # others' requests excluded


def test_partial_id_volunteer_own_and_managed():
    assert run("0043", VOLUNTEER).id_matches == [R_MANAGED]
    assert run("0050", VOLUNTEER).id_matches == []


def test_partial_id_steward_all_requests_and_volunteer_sids():
    assert R_OPEN_OTHER in run("0050", STEWARD).id_matches
    matches = run("001043", STEWARD).id_matches
    assert OTHER_VOL in matches
    assert OTHER_BEN not in run("001044", STEWARD).id_matches


def test_partial_id_admin_includes_all_sids():
    assert OTHER_BEN in run("001044", ADMIN).id_matches


def test_partial_never_fuzzy():
    assert run("0024", BENEFICIARY).id_matches == []  # digits swapped


def test_deleted_excluded_from_partial():
    assert R_DELETED not in run("0052", SUPER_ADMIN).id_matches


# --- rate limiting ---

def test_rate_limit_blocks_after_limit():
    now = [0.0]
    limiter = RateLimiter(limit=2, window_seconds=60, clock=lambda: now[0])
    assert not run("0042", BENEFICIARY, limiter=limiter).rate_limited
    assert not run("0042", BENEFICIARY, limiter=limiter).rate_limited
    assert run("0042", BENEFICIARY, limiter=limiter).rate_limited
    now[0] = 61.0
    assert not run("0042", BENEFICIARY, limiter=limiter).rate_limited


def test_plain_words_do_not_use_rate_limit():
    limiter = RateLimiter(limit=1)
    run("donate winter clothes", VOLUNTEER, limiter=limiter)
    assert not run("0042", BENEFICIARY, limiter=limiter).rate_limited
