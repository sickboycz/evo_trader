from engine_py.policy.policy_engine import PolicyConfig, policy_within_bounds
from engine_py.policy.preset_library import list_policy_preset_ids, load_policy_presets


def test_policy_preset_library_loads_and_validates() -> None:
    cfg = PolicyConfig()
    presets = load_policy_presets(policy_config=cfg)
    assert set(presets.keys()) == {
        "BALANCED",
        "CONSERVATIVE",
        "ENFORCEMENT",
        "GROWTH",
        "HARD_BORDERS",
        "INNOVATION",
        "OPEN_DOORS",
        "ROBOTOCRACY",
    }
    for preset in presets.values():
        assert policy_within_bounds(preset.policy, cfg)


def test_policy_preset_id_listing_is_sorted() -> None:
    ids = list_policy_preset_ids()
    assert ids == sorted(ids)
    assert "BALANCED" in ids
