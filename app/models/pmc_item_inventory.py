"""Manual inventory counts and shortages for additive, outstanding demand."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from app.models.pmc_needed_items import ConsumableTotals


# QSpinBox uses signed 32-bit integers. Keep persisted values editable.
MAX_ITEM_COUNT = 2_147_483_647


@dataclass(frozen=True)
class ItemInventory:
    owned: int
    fir: int | None

    def __post_init__(self):
        if type(self.owned) is not int or not 0 <= self.owned <= MAX_ITEM_COUNT or (
            self.fir is not None and (type(self.fir) is not int or not 0 <= self.fir <= self.owned)
        ):
            raise ValueError("Item counts must satisfy 0 ≤ FIR ≤ Owned.")

    def with_owned(self, owned: int) -> "ItemInventory":
        fir = 0 if owned == 0 else None if self.fir is None else min(self.fir, owned)
        return ItemInventory(owned, fir)


@dataclass(frozen=True)
class ItemShortage:
    state: str
    units: int | None = None
    fir_units: int | None = None


def item_shortage(inventory: ItemInventory | None, *totals: ConsumableTotals) -> ItemShortage:
    """Allocate FIR units once across all selected additive demands."""
    if not totals or all(part.remaining.maximum == 0 for part in totals):
        return ItemShortage("none")
    if any(part.remaining.exact is None or part.remaining_fir.exact is None for part in totals):
        return ItemShortage("verify")
    if inventory is None:
        return ItemShortage("not_recorded")
    remaining = sum(part.remaining.exact for part in totals)
    fir_remaining = sum(part.remaining_fir.exact for part in totals)
    if fir_remaining and inventory.fir is None and inventory.owned > 0:
        return ItemShortage("fir_not_recorded")
    missing_fir = max(0, fir_remaining - (inventory.fir or 0))
    return ItemShortage("exact", max(missing_fir, remaining - inventory.owned), missing_fir)
