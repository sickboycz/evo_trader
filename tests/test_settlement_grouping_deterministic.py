from engine_py.core.simcore import Engine


def test_settlement_grouping_is_deterministic() -> None:
    a = Engine(seed=306, market_data_gate_enabled=False, family_count=60)
    b = Engine(seed=306, market_data_gate_enabled=False, family_count=60)

    a_villages = [(v.id, tuple(v.family_ids)) for v in a.state.villages]
    b_villages = [(v.id, tuple(v.family_ids)) for v in b.state.villages]
    assert a_villages == b_villages

    a_towns = [(t.id, tuple(t.village_ids)) for t in a.state.towns]
    b_towns = [(t.id, tuple(t.village_ids)) for t in b.state.towns]
    assert a_towns == b_towns

    a_cities = [(c.id, tuple(c.town_ids), c.admin_capacity) for c in a.state.cities]
    b_cities = [(c.id, tuple(c.town_ids), c.admin_capacity) for c in b.state.cities]
    assert a_cities == b_cities

    assigned = sorted(fid for village in a.state.villages for fid in village.family_ids)
    expected = sorted(family.id for family in a.state.families)
    assert assigned == expected
