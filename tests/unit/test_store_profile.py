import uuid
from pathlib import Path

from app.memory.store import ProfileStore


def test_store_create_patch_undo(tmp_path: Path):
    store = ProfileStore(sqlite_path=str(tmp_path / "test.db"))
    user_id = f"test_user_{uuid.uuid4().hex}"
    snap1 = store.get_profile(user_id)
    assert snap1.version == 0
    patch1 = {"filing": {"filing_year": 2025}}
    snap2, diff1 = store.apply_patch(user_id, patch1)
    assert snap2.version == 1
    action_id = f"action_{uuid.uuid4().hex}"
    store.commit_action(user_id, action_id, "set_filing_year", patch1, "hash1", diff1, True)
    snap3 = store.undo_action(user_id, f"undo:{action_id}")
    assert snap3.version == 2
    assert "filing" not in snap3.data or "filing_year" not in snap3.data.get("filing", {})


def test_a_nested_change_is_in_the_diff_and_undo_reverts_it(tmp_path: Path):
    # Regression: a shallow copy made the "before" profile change with the merge, so the diff of a
    # nested change was empty, the audit log showed nothing and undo couldn't revert it.
    store = ProfileStore(sqlite_path=str(tmp_path / "test.db"))
    store.apply_patch("u", {"deductions": {"home_office_days": 10}})
    patch = {"deductions": {"home_office_days": 80}}
    snap, diff = store.apply_patch("u", patch)
    assert diff == [{"path": "deductions.home_office_days", "old": 10, "new": 80}]
    store.commit_action("u", "a1", "update", patch, "", diff, True)
    assert store.undo_action("u", "undo:a1").data["deductions"]["home_office_days"] == 10


def test_conversation_memory_is_saved_without_a_new_version(tmp_path: Path):
    store = ProfileStore(sqlite_path=str(tmp_path / "test.db"))
    store.apply_patch("u", {"filing": {"filing_year": 2025}})
    store.save_nlu_memory("u", {"entities": [{"kind": "equipment_item"}]})
    profile = store.get_profile("u")
    assert profile.version == 1
    assert profile.data["nlu_memory"] == {"entities": [{"kind": "equipment_item"}]}
    assert profile.data["filing"] == {"filing_year": 2025}
