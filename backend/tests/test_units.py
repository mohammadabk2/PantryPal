from decimal import Decimal

from app.recipes.units import Unit, UnitKind, convert, to_base, unit_kind


def test_every_unit_has_a_kind():
    for unit in Unit:
        assert isinstance(unit_kind(unit), UnitKind)


def test_to_base():
    assert to_base(Decimal("1.5"), Unit.KG) == (Decimal(1500), UnitKind.MASS)
    assert to_base(Decimal(2), Unit.TBSP) == (Decimal(30), UnitKind.VOLUME)
    assert to_base(Decimal(4), Unit.PCS) == (Decimal(4), UnitKind.COUNT)


def test_convert_same_kind():
    assert convert(Decimal(500), Unit.G, Unit.KG) == Decimal("0.5")
    assert convert(Decimal(1), Unit.CUP, Unit.ML) == Decimal(240)
    assert convert(Decimal(3), Unit.TSP, Unit.TBSP) == Decimal(1)


def test_convert_different_kinds_is_none():
    assert convert(Decimal(1), Unit.KG, Unit.L) is None
    assert convert(Decimal(1), Unit.PCS, Unit.G) is None


def test_convert_pieces_and_weight():
    onion = Decimal(150)
    assert convert(Decimal(2), Unit.PCS, Unit.G, onion) == Decimal(300)
    assert convert(Decimal(2), Unit.PCS, Unit.KG, onion) == Decimal("0.3")
    assert convert(Decimal("1.5"), Unit.KG, Unit.PCS, onion) == Decimal(10)


def test_piece_weight_changes_nothing_else():
    onion = Decimal(150)
    assert convert(Decimal(500), Unit.G, Unit.KG, onion) == Decimal("0.5")
    assert convert(Decimal(3), Unit.PCS, Unit.PCS, onion) == Decimal(3)
    assert convert(Decimal(1), Unit.PCS, Unit.ML, onion) is None


def test_convert_spoons_and_weight():
    honey = Decimal(7)
    assert convert(Decimal(2), Unit.TSP, Unit.G, tsp_grams=honey) == Decimal(14)
    assert convert(Decimal(1), Unit.TBSP, Unit.G, tsp_grams=honey) == Decimal(21)
    assert convert(Decimal("0.35"), Unit.KG, Unit.TSP, tsp_grams=honey) == Decimal(50)
    assert convert(Decimal(1), Unit.PCS, Unit.TSP, tsp_grams=honey) is None
    assert convert(Decimal(1), Unit.TBSP, Unit.TSP, tsp_grams=honey) == Decimal(3)
