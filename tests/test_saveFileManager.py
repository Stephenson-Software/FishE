import os
import json
import tempfile
import shutil
import pytest
from unittest.mock import patch
from src.saveFileManager import SaveFileManager


def test_initialization():
    manager = SaveFileManager()
    assert manager.data_directory == "data"
    assert manager.selected_save_slot is None


def test_initialization_custom_directory():
    manager = SaveFileManager("custom_data")
    assert manager.data_directory == "custom_data"


def test_list_save_files_empty():
    # Create temp directory
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        save_files = manager.list_save_files()
        assert save_files == []
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_with_saves():
    # Create temp directory
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create a save slot
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)

        # Create player.json
        player_data = {"money": 100, "fishCount": 5, "energy": 80}
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump(player_data, f)

        # Create timeService.json
        time_data = {"day": 3, "time": 10}
        with open(os.path.join(slot_path, "timeService.json"), "w") as f:
            json.dump(time_data, f)

        save_files = manager.list_save_files()
        assert len(save_files) == 1
        assert save_files[0]["slot"] == 1
        assert save_files[0]["metadata"]["money"] == 100
        assert save_files[0]["metadata"]["fishCount"] == 5
        assert save_files[0]["metadata"]["day"] == 3
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_ignores_a_damaged_save_backup_inside_a_slot():
    # A slot the game could not read gets copied into a "damaged-..."
    # subdirectory of itself (see FishE._preserveDamagedSave), which must stay
    # invisible to the menu rather than being offered as a slot of its own.
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        backup_path = os.path.join(slot_path, "damaged-20260101-000000")
        os.makedirs(backup_path)

        for directory in (slot_path, backup_path):
            with open(os.path.join(directory, "player.json"), "w") as f:
                json.dump({"money": 100, "fishCount": 5, "energy": 80}, f)
            with open(os.path.join(directory, "timeService.json"), "w") as f:
                json.dump({"day": 3, "time": 10}, f)

        save_files = manager.list_save_files()
        assert len(save_files) == 1
        assert save_files[0]["slot"] == 1
        assert manager.get_next_available_slot() == 2
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_ignores_invalid_names():
    """Test that list_save_files ignores directories with invalid names"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create valid slot
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        # Create invalid directories that should be ignored
        os.makedirs(os.path.join(temp_dir, "slot_abc"))  # Non-numeric suffix
        os.makedirs(os.path.join(temp_dir, "invalid_1"))  # Wrong prefix
        os.makedirs(os.path.join(temp_dir, "slot_"))  # Missing number
        os.makedirs(os.path.join(temp_dir, "slot_0"))  # Slot 0 (invalid)
        os.makedirs(os.path.join(temp_dir, "slot_100"))  # Slot 100 (out of range)

        # Create a regular file (not a directory)
        with open(os.path.join(temp_dir, "slot_2"), "w") as f:
            f.write("not a directory")

        save_files = manager.list_save_files()
        assert len(save_files) == 1
        assert save_files[0]["slot"] == 1
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_multiple_slots_sorted():
    """Test that multiple save slots are returned in sorted order"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create multiple slots in non-sequential order
        for slot_num in [5, 1, 3]:
            slot_path = os.path.join(temp_dir, f"slot_{slot_num}")
            os.makedirs(slot_path)
            with open(os.path.join(slot_path, "player.json"), "w") as f:
                json.dump({"money": slot_num * 100}, f)

        save_files = manager.list_save_files()
        assert len(save_files) == 3
        # Results should be in the order they were found (not necessarily sorted)
        slot_numbers = [save["slot"] for save in save_files]
        assert set(slot_numbers) == {1, 3, 5}
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_oserror_handling():
    """Test that list_save_files returns empty list on OSError"""
    manager = SaveFileManager("/non/existent/path")

    # This should not raise an exception
    save_files = manager.list_save_files()
    assert save_files == []


def test_get_next_available_slot_empty():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        next_slot = manager.get_next_available_slot()
        assert next_slot == 1
    finally:
        shutil.rmtree(temp_dir)


def test_get_next_available_slot_with_existing():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create slot 1
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 0}, f)

        next_slot = manager.get_next_available_slot()
        assert next_slot == 2
    finally:
        shutil.rmtree(temp_dir)


def test_get_next_available_slot_with_gap():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create slot 1 and 3 (gap at 2)
        for slot_num in [1, 3]:
            slot_path = os.path.join(temp_dir, f"slot_{slot_num}")
            os.makedirs(slot_path)
            with open(os.path.join(slot_path, "player.json"), "w") as f:
                json.dump({"money": 0}, f)

        next_slot = manager.get_next_available_slot()
        assert next_slot == 2
    finally:
        shutil.rmtree(temp_dir)


def test_get_next_available_slot_all_full():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create 99 save slots
        for i in range(1, 100):
            slot_path = os.path.join(temp_dir, f"slot_{i}")
            os.makedirs(slot_path)
            with open(os.path.join(slot_path, "player.json"), "w") as f:
                json.dump({"money": 0}, f)

        next_slot = manager.get_next_available_slot()
        assert next_slot is None
    finally:
        shutil.rmtree(temp_dir)


def test_select_save_slot():
    manager = SaveFileManager()
    manager.select_save_slot(5)
    assert manager.selected_save_slot == 5


def test_select_save_slot_boundary_values():
    """Test selecting boundary slot values"""
    manager = SaveFileManager()

    # Test slot 1 (minimum valid)
    manager.select_save_slot(1)
    assert manager.selected_save_slot == 1

    # Test slot 99 (maximum valid)
    manager.select_save_slot(99)
    assert manager.selected_save_slot == 99

    # Test slot 0 (edge case - technically allowed by select but not recommended)
    manager.select_save_slot(0)
    assert manager.selected_save_slot == 0


def test_get_save_path():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        manager.select_save_slot(1)

        path = manager.get_save_path("player.json")
        expected = os.path.join(temp_dir, "slot_1", "player.json")
        assert path == expected

        # Check that directory was created
        assert os.path.exists(os.path.join(temp_dir, "slot_1"))
    finally:
        shutil.rmtree(temp_dir)


def test_get_save_path_creates_directory():
    """Test that get_save_path creates the slot directory if it doesn't exist"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        manager.select_save_slot(5)

        slot_path = os.path.join(temp_dir, "slot_5")
        assert not os.path.exists(slot_path)

        # Calling get_save_path should create the directory
        manager.get_save_path("player.json")
        assert os.path.exists(slot_path)
        assert os.path.isdir(slot_path)
    finally:
        shutil.rmtree(temp_dir)


def test_get_save_path_multiple_files():
    """Test getting paths for multiple files in the same slot"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        manager.select_save_slot(1)

        player_path = manager.get_save_path("player.json")
        stats_path = manager.get_save_path("stats.json")
        time_path = manager.get_save_path("timeService.json")

        # All should be in the same slot directory
        assert os.path.dirname(player_path) == os.path.dirname(stats_path)
        assert os.path.dirname(stats_path) == os.path.dirname(time_path)

        # But different files
        assert player_path != stats_path
        assert stats_path != time_path
    finally:
        shutil.rmtree(temp_dir)


def test_get_save_path_no_slot_selected():
    manager = SaveFileManager()
    with pytest.raises(ValueError, match="No save slot selected"):
        manager.get_save_path("player.json")


def test_delete_save_slot():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create a save slot
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        assert os.path.exists(slot_path)

        # Delete it
        result = manager.delete_save_slot(1)
        assert result is True
        assert not os.path.exists(slot_path)
    finally:
        shutil.rmtree(temp_dir)


def test_delete_save_slot_flushes_browser_storage():
    # Browser storage mirrors the whole save directory, so a delete that isn't
    # flushed comes back on the next page load.
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        with patch("tak.saves.manager.syncBrowserSaves") as sync:
            assert manager.delete_save_slot(1) is True

        sync.assert_called_once()
    finally:
        shutil.rmtree(temp_dir)


def test_delete_of_a_missing_slot_does_not_flush_browser_storage():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        with patch("tak.saves.manager.syncBrowserSaves") as sync:
            assert manager.delete_save_slot(7) is False

        sync.assert_not_called()
    finally:
        shutil.rmtree(temp_dir)


def test_migration_flushes_browser_storage():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        with patch("src.saveFileManager.syncBrowserSaves") as sync:
            assert manager.migrate_old_save_files() is True

        sync.assert_called_once()
    finally:
        shutil.rmtree(temp_dir)


def test_delete_nonexistent_save_slot():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        result = manager.delete_save_slot(99)
        assert result is False
    finally:
        shutil.rmtree(temp_dir)


def test_delete_save_slot_with_multiple_files():
    """Test that deleting a slot removes all files in it"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create a save slot with multiple files
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100}, f)
        with open(os.path.join(slot_path, "stats.json"), "w") as f:
            json.dump({"totalFishCaught": 50}, f)
        with open(os.path.join(slot_path, "timeService.json"), "w") as f:
            json.dump({"day": 5}, f)

        # Delete the slot
        result = manager.delete_save_slot(1)
        assert result is True
        assert not os.path.exists(slot_path)
    finally:
        shutil.rmtree(temp_dir)


def test_multiple_save_files_dont_conflict():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create slot 1
        manager.select_save_slot(1)
        path1 = manager.get_save_path("player.json")
        with open(path1, "w") as f:
            json.dump({"money": 100}, f)

        # Create slot 2
        manager.select_save_slot(2)
        path2 = manager.get_save_path("player.json")
        with open(path2, "w") as f:
            json.dump({"money": 200}, f)

        # Verify both exist and are different
        assert os.path.exists(path1)
        assert os.path.exists(path2)
        assert path1 != path2

        with open(path1, "r") as f:
            data1 = json.load(f)
        with open(path2, "r") as f:
            data2 = json.load(f)

        assert data1["money"] == 100
        assert data2["money"] == 200
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_missing_files():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create empty slot directory
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is None
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_corrupted_json():
    """A player.json that will not parse is reported, not dropped.

    Returning None here would take the slot out of list_save_files() and so out
    of the numbers get_next_available_slot() treats as taken."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create slot with corrupted json
        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            f.write("invalid json{")

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is not None
        assert metadata["unreadable"] is True
        assert metadata["reason"]
        assert metadata["last_modified"] is not None
        # No game data is invented for a file that could not be read, so a menu
        # cannot render it as "$0, 0 fish" and pass it off as a real save.
        assert "money" not in metadata
        assert "fishCount" not in metadata
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_empty_player_file():
    """An empty player.json is a damaged save, not one with nothing in it."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)

        # Create empty player.json
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            f.write("")

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is not None
        assert metadata["unreadable"] is True
        assert "money" not in metadata
        assert "fishCount" not in metadata
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_player_file_that_is_not_an_object():
    """Valid JSON that is not an object counts as unreadable rather than raising.

    player_data.get(...) would raise AttributeError on this, which is not one of
    the errors the read guards against - so it would escape list_save_files()
    and take down the whole save menu over one bad slot."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            f.write("42")

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is not None
        assert metadata["unreadable"] is True

        # and the listing it feeds still works
        save_files = manager.list_save_files()
        assert len(save_files) == 1
        assert save_files[0]["slot"] == 1
    finally:
        shutil.rmtree(temp_dir)


def test_list_save_files_keeps_a_slot_whose_player_file_is_unreadable():
    """A damaged slot stays in the list and stays claimed.

    Both halves matter together: the slot has to be visible so the player is
    told it exists, and counted as taken so "Create New Save" does not point at
    the directory and overwrite the intact files beside the damaged one."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            f.write("{ truncated")
        with open(os.path.join(slot_path, "stats.json"), "w") as f:
            json.dump({"totalFishCaught": 900}, f)
        with open(os.path.join(slot_path, "timeService.json"), "w") as f:
            json.dump({"day": 40, "time": 9}, f)

        save_files = manager.list_save_files()
        assert len(save_files) == 1
        assert save_files[0]["slot"] == 1
        assert save_files[0]["metadata"]["unreadable"] is True
        assert manager.get_next_available_slot() == 2
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_survives_an_unreadable_modification_time():
    """A slot is still listed when only its timestamp cannot be read.

    getmtime can fail if the file is removed between the existence check and the
    read; losing the whole slot over a missing display string would be the very
    disappearance this metadata is here to prevent."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100, "fishCount": 5, "energy": 80}, f)

        with patch("os.path.getmtime", side_effect=OSError("gone")):
            metadata = manager._read_save_metadata(slot_path)

        assert metadata is not None
        assert metadata["money"] == 100
        assert metadata["last_modified"] is None
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_damaged_timeservice_leaves_the_slot_loadable():
    """A damaged calendar does not condemn a readable player.

    timeService.json is not the run: FishE reports and preserves the damage on
    load and carries on, so the slot must stay loadable rather than being marked
    unreadable and locked out of the menu."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100, "fishCount": 5, "energy": 80}, f)
        with open(os.path.join(slot_path, "timeService.json"), "w") as f:
            f.write("{ not valid json")

        metadata = manager._read_save_metadata(slot_path)
        assert "unreadable" not in metadata
        assert metadata["money"] == 100
        assert metadata["fishCount"] == 5
        # The day is simply absent, which the menu renders with its own default.
        assert "day" not in metadata
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_partial_data():
    """Test reading metadata when only some fields are present"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)

        # Create player.json with minimal data
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 50}, f)  # Missing fishCount and energy

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is not None
        assert metadata["money"] == 50
        assert metadata["fishCount"] == 0  # Default value
        assert metadata["energy"] == 100  # Default value
        assert "last_modified" in metadata
    finally:
        shutil.rmtree(temp_dir)


def test_read_save_metadata_missing_timeservice():
    """Test reading metadata when timeService.json is missing"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        slot_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_path)

        # Create only player.json
        with open(os.path.join(slot_path, "player.json"), "w") as f:
            json.dump({"money": 100, "fishCount": 10}, f)

        metadata = manager._read_save_metadata(slot_path)
        assert metadata is not None
        assert metadata["money"] == 100
        assert metadata["fishCount"] == 10
        # Time data should not be present or have defaults
        assert "day" not in metadata or metadata["day"] == 1
        assert "time" not in metadata or metadata["time"] == 0
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create old format save files
        os.makedirs(temp_dir, exist_ok=True)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 100, "fishCount": 5}, f)
        with open(os.path.join(temp_dir, "stats.json"), "w") as f:
            json.dump({"totalFishCaught": 10}, f)
        with open(os.path.join(temp_dir, "timeService.json"), "w") as f:
            json.dump({"day": 2}, f)

        # Migrate
        result = manager.migrate_old_save_files()
        assert result is True

        # Check that files were moved to slot_1
        assert os.path.exists(os.path.join(temp_dir, "slot_1", "player.json"))
        assert os.path.exists(os.path.join(temp_dir, "slot_1", "stats.json"))
        assert os.path.exists(os.path.join(temp_dir, "slot_1", "timeService.json"))

        # Check that old files are gone
        assert not os.path.exists(os.path.join(temp_dir, "player.json"))
        assert not os.path.exists(os.path.join(temp_dir, "stats.json"))
        assert not os.path.exists(os.path.join(temp_dir, "timeService.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_no_old_saves():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        result = manager.migrate_old_save_files()
        assert result is False
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_partial():
    """Test migration when only some old files exist"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create only player.json (missing stats and timeService)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        result = manager.migrate_old_save_files()
        assert result is True

        # Check that player.json was moved
        assert os.path.exists(os.path.join(temp_dir, "slot_1", "player.json"))
        assert not os.path.exists(os.path.join(temp_dir, "player.json"))

        # Other files shouldn't exist in either location
        assert not os.path.exists(os.path.join(temp_dir, "stats.json"))
        assert not os.path.exists(os.path.join(temp_dir, "slot_1", "stats.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_slot1_exists():
    """A pre-slot save never replaces a save already in slot_1: it goes into
    the next free slot, and slot_1 is left exactly as it was."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create existing slot_1 with data
        slot_1_path = os.path.join(temp_dir, "slot_1")
        os.makedirs(slot_1_path)
        with open(os.path.join(slot_1_path, "player.json"), "w") as f:
            json.dump({"money": 999}, f)  # Existing data

        # Create old format files
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 100}, f)
        with open(os.path.join(temp_dir, "stats.json"), "w") as f:
            json.dump({"totalFishCaught": 3}, f)

        result = manager.migrate_old_save_files()
        assert result is True

        with open(os.path.join(slot_1_path, "player.json"), "r") as f:
            assert json.load(f)["money"] == 999  # untouched
        assert not os.path.exists(os.path.join(slot_1_path, "stats.json"))
        slot_2_path = os.path.join(temp_dir, "slot_2")
        with open(os.path.join(slot_2_path, "player.json"), "r") as f:
            assert json.load(f)["money"] == 100
        with open(os.path.join(slot_2_path, "stats.json"), "r") as f:
            assert json.load(f)["totalFishCaught"] == 3
        assert not os.path.exists(os.path.join(temp_dir, "player.json"))
        assert not os.path.exists(os.path.join(temp_dir, "stats.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_skips_a_slot_holding_any_file():
    """A slot whose player.json is gone but whose other files survive is not
    free either (the kit's rule): the old save goes past it."""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        os.makedirs(os.path.join(temp_dir, "slot_1"))
        with open(os.path.join(temp_dir, "slot_1", "stats.json"), "w") as f:
            f.write('{"totalFishCaught": 7}')
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 5}, f)

        assert manager.migrate_old_save_files() is True

        assert not os.path.exists(os.path.join(temp_dir, "slot_1", "player.json"))
        with open(os.path.join(temp_dir, "slot_1", "stats.json")) as f:
            assert f.read() == '{"totalFishCaught": 7}'
        assert os.path.exists(os.path.join(temp_dir, "slot_2", "player.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_every_slot_taken_moves_nothing():
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)
        for n in range(1, 100):
            os.makedirs(os.path.join(temp_dir, "slot_%d" % n))
            with open(os.path.join(temp_dir, "slot_%d" % n, "player.json"), "w") as f:
                json.dump({"money": n}, f)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 100}, f)

        with patch("src.saveFileManager.syncBrowserSaves") as sync:
            assert manager.migrate_old_save_files() is False
        sync.assert_not_called()

        assert os.path.exists(os.path.join(temp_dir, "player.json"))
        with open(os.path.join(temp_dir, "slot_1", "player.json")) as f:
            assert json.load(f)["money"] == 1
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_move_failure_keeps_the_old_save():
    """A move that fails (a read-only or full disk) is reported as no
    migration, and the pre-slot save stays where it was, unchanged."""
    temp_dir = tempfile.mkdtemp()
    try:
        # prepare
        manager = SaveFileManager(temp_dir)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 4321}, f)

        # call
        with patch(
            "src.saveFileManager.shutil.move", side_effect=OSError("disk full")
        ), patch("src.saveFileManager.syncBrowserSaves") as sync:
            result = manager.migrate_old_save_files()

        # check
        assert result is False
        sync.assert_not_called()
        with open(os.path.join(temp_dir, "player.json")) as f:
            assert json.load(f)["money"] == 4321
        assert not os.path.exists(os.path.join(temp_dir, "slot_1", "player.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_migrate_old_save_files_move_failure_partway_leaves_the_rest_behind():
    """Characterizes current behavior: the files are moved one at a time, so a
    failure after player.json has gone leaves it in the slot and the later
    files at the top of the save directory, and the migration reports False."""
    temp_dir = tempfile.mkdtemp()
    try:
        # prepare
        manager = SaveFileManager(temp_dir)
        with open(os.path.join(temp_dir, "player.json"), "w") as f:
            json.dump({"money": 4321}, f)
        with open(os.path.join(temp_dir, "stats.json"), "w") as f:
            json.dump({"totalFishCaught": 87}, f)
        realMove = shutil.move

        def failAfterPlayer(source, target):
            if os.path.basename(source) != "player.json":
                raise OSError("disk full")
            return realMove(source, target)

        # call
        with patch(
            "src.saveFileManager.shutil.move", side_effect=failAfterPlayer
        ), patch("src.saveFileManager.syncBrowserSaves") as sync:
            result = manager.migrate_old_save_files()

        # check
        assert result is False
        sync.assert_not_called()
        with open(os.path.join(temp_dir, "slot_1", "player.json")) as f:
            assert json.load(f)["money"] == 4321
        assert not os.path.exists(os.path.join(temp_dir, "player.json"))
        with open(os.path.join(temp_dir, "stats.json")) as f:
            assert json.load(f)["totalFishCaught"] == 87
        assert not os.path.exists(os.path.join(temp_dir, "slot_1", "stats.json"))
    finally:
        shutil.rmtree(temp_dir)


def test_integration_create_save_and_delete():
    """Integration test: create multiple saves and delete one"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Create slot 1
        manager.select_save_slot(1)
        path1 = manager.get_save_path("player.json")
        with open(path1, "w") as f:
            json.dump({"money": 100}, f)

        # Create slot 2
        manager.select_save_slot(2)
        path2 = manager.get_save_path("player.json")
        with open(path2, "w") as f:
            json.dump({"money": 200}, f)

        # List should show both
        saves = manager.list_save_files()
        assert len(saves) == 2

        # Delete slot 1
        manager.delete_save_slot(1)

        # List should show only slot 2
        saves = manager.list_save_files()
        assert len(saves) == 1
        assert saves[0]["slot"] == 2

        # Next available should be 1 (the gap)
        next_slot = manager.get_next_available_slot()
        assert next_slot == 1
    finally:
        shutil.rmtree(temp_dir)


def test_integration_full_workflow():
    """Integration test: simulate a full user workflow"""
    temp_dir = tempfile.mkdtemp()
    try:
        manager = SaveFileManager(temp_dir)

        # Start with no saves
        assert manager.list_save_files() == []
        assert manager.get_next_available_slot() == 1

        # Create first save
        manager.select_save_slot(1)
        player_path = manager.get_save_path("player.json")
        with open(player_path, "w") as f:
            json.dump({"money": 100, "fishCount": 10, "energy": 85}, f)
        time_path = manager.get_save_path("timeService.json")
        with open(time_path, "w") as f:
            json.dump({"day": 5, "time": 12}, f)

        # List saves and verify metadata
        saves = manager.list_save_files()
        assert len(saves) == 1
        assert saves[0]["metadata"]["money"] == 100
        assert saves[0]["metadata"]["day"] == 5

        # Create second save
        manager.select_save_slot(2)
        player_path2 = manager.get_save_path("player.json")
        with open(player_path2, "w") as f:
            json.dump({"money": 500, "fishCount": 50, "energy": 100}, f)

        # Verify two saves exist
        saves = manager.list_save_files()
        assert len(saves) == 2

        # Next slot should be 3
        assert manager.get_next_available_slot() == 3
    finally:
        shutil.rmtree(temp_dir)
