"""Archive lookup for full Request IDs the database doesn't have (#273, step 7)."""
from services.id_handling import (
    ADMIN, BENEFICIARY, STEWARD, VOLUNTEER,
    ArchivedRequest, RateLimiter, RequestRecord, handle_ids,
)

R_LIVE = "REQ-00-000-001-0042"       # still in the database
R_ARCHIVED = "REQ-00-000-003-0070"   # moved to S3, resolved
R_ARCHIVED_OPEN = "REQ-00-000-003-0071"
R_NOWHERE = "REQ-00-000-009-0099"

ME = "SID-00-000-001-042"
STRANGER = "SID-00-000-001-099"


class FakeStore:
    def get_request(self, rid):
        return RequestRecord(R_LIVE, "CREATED") if rid == R_LIVE else None
    def get_person(self, sid): return None
    def own_request_ids(self, user): return {R_LIVE} if user == ME else set()
    def managed_request_ids(self, user): return set()
    def all_request_ids(self): return {R_LIVE}
    def volunteer_sids(self): return set()
    def all_sids(self): return set()


class FakeArchive:
    def __init__(self):
        self.calls = []
        self.records = {
            R_ARCHIVED: ArchivedRequest(R_ARCHIVED, "RESOLVED", creator_sid=ME,
                                        volunteers_assigned=("SID-00-000-001-050",)),
            R_ARCHIVED_OPEN: ArchivedRequest(R_ARCHIVED_OPEN, "CREATED",
                                             creator_sid="SID-00-000-001-060"),
        }

    def get_archived_request(self, rid):
        self.calls.append(rid)
        return self.records.get(rid)


class BrokenArchive:
    def get_archived_request(self, rid):
        raise ConnectionError("S3 unavailable")


def run(text, role, user=ME, archive=None):
    return handle_ids(text.lower(), user, role, FakeStore(), RateLimiter(), archive=archive)


def test_archived_request_is_found_and_marked_archived():
    r = run(R_ARCHIVED, BENEFICIARY, archive=FakeArchive())
    assert r.open_record.id == R_ARCHIVED
    assert r.view == "full" and r.archived is True


def test_archive_not_tried_when_database_has_the_request():
    archive = FakeArchive()
    r = run(R_LIVE, BENEFICIARY, archive=archive)
    assert r.open_record.id == R_LIVE and r.archived is False
    assert archive.calls == []


def test_missing_from_both_is_not_found():
    archive = FakeArchive()
    r = run(R_NOWHERE, ADMIN, archive=archive)
    assert r.open_record is None
    assert archive.calls == [R_NOWHERE]


def test_same_role_checks_hide_others_closed_archived_request():
    r = run(R_ARCHIVED, BENEFICIARY, user=STRANGER, archive=FakeArchive())
    assert r.open_record is None


def test_assigned_volunteer_sees_archived_request_in_full():
    r = run(R_ARCHIVED, VOLUNTEER, user="SID-00-000-001-050", archive=FakeArchive())
    assert r.view == "full" and r.archived is True


def test_steward_sees_any_archived_request():
    r = run(R_ARCHIVED, STEWARD, user=STRANGER, archive=FakeArchive())
    assert r.view == "full"


def test_others_open_archived_request_is_a_summary():
    r = run(R_ARCHIVED_OPEN, BENEFICIARY, archive=FakeArchive())
    assert r.view == "summary" and r.archived is True


def test_archive_failure_counts_as_not_found():
    r = run(R_ARCHIVED, ADMIN, archive=BrokenArchive())
    assert r.open_record is None and r.rate_limited is False


def test_without_an_archive_behaviour_is_unchanged():
    r = run(R_ARCHIVED, ADMIN)
    assert r.open_record is None and r.archived is False
