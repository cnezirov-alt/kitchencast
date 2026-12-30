from __future__ import annotations

from dataclasses import dataclass

RECIPE_UNITS = ("G", "KG", "ML", "L", "UNIT")
BASE_UNITS = ("KG", "L", "UNIT")


_DIRECT = {
    ("G", "KG"): 1 / 1000, ("KG", "KG"): 1.0,
    ("ML", "L"): 1 / 1000, ("L", "L"): 1.0,
    ("UNIT", "UNIT"): 1.0,
}


class UnitConversionError(ValueError):
    pass


@dataclass(frozen=True)
class IngredientUnit:
    base_unit: str
    unit_weight_g: float | None = None
    density_g_per_ml: float | None = None


def _to_grams(qty: float, unit: str, ing: IngredientUnit) -> float:
    if unit == "G":
        return qty
    if unit == "KG":
        return qty * 1000
    if unit in ("ML", "L"):
        if not ing.density_g_per_ml:
            raise UnitConversionError(f"{unit} needs the ingredient's density (g/ml)")
        return qty * (1000 if unit == "L" else 1) * ing.density_g_per_ml
    if unit == "UNIT":
        if not ing.unit_weight_g:
            raise UnitConversionError("pieces need the ingredient's unit weight (g)")
        return qty * ing.unit_weight_g
    raise UnitConversionError(f"unknown unit {unit}")


def _from_grams(grams: float, base: str, ing: IngredientUnit) -> float:
    if base == "KG":
        return grams / 1000
    if base == "L":
        if not ing.density_g_per_ml:
            raise UnitConversionError("conversion to litres needs the ingredient's density (g/ml)")
        return grams / ing.density_g_per_ml / 1000
    if base == "UNIT":
        if not ing.unit_weight_g:
            raise UnitConversionError("conversion to pieces needs the ingredient's unit weight (g)")
        return grams / ing.unit_weight_g
    raise UnitConversionError(f"unknown base unit {base}")


def to_base(qty: float, recipe_unit: str, ing: IngredientUnit) -> float:
    recipe_unit, base = recipe_unit.upper(), ing.base_unit.upper()
    if recipe_unit not in RECIPE_UNITS:
        raise UnitConversionError(f"unknown recipe unit {recipe_unit}")
    if base not in BASE_UNITS:
        raise UnitConversionError(f"unknown base unit {base}")
    factor = _DIRECT.get((recipe_unit, base))
    if factor is not None:
        return qty * factor
    return _from_grams(_to_grams(qty, recipe_unit, ing), base, ing)


def gross_per_portion(qty: float, recipe_unit: str, yield_pct: float, ing: IngredientUnit) -> float:
    if not 0.10 <= yield_pct <= 3.00:
        raise UnitConversionError("yield must be between 0.10 and 3.00")
    if qty <= 0:
        raise UnitConversionError("quantity per portion must be greater than 0")
    return to_base(qty, recipe_unit, ing) / yield_pct
