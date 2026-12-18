"""Карточка отдельного зала — агрегат каталога."""

from dataclasses import dataclass

from .events import CatalogEvent, TariffChanged, VenueEdited


@dataclass(frozen=True)
class VenueCard:
    id: int
    version: int
    fields: dict

    def public(self) -> dict:
        return {**self.fields, "id": self.id, "version": self.version}

    @property
    def dataset(self) -> str:
        return "demo" if self.fields["demo"] else "real"

    def tariff(self) -> dict:
        return {k: self.fields[k] for k in ("rate", "weekend_rate", "min_hours")}

    def revise(self, fields: dict) -> tuple["VenueCard", CatalogEvent | None]:
        if self.fields == fields:
            return self, None
        updated = VenueCard(self.id, self.version + 1, fields)
        entered = updated.dataset if updated.dataset != self.dataset else None
        if self.tariff() != updated.tariff():
            return updated, TariffChanged(
                self.id, updated.version, self.tariff(), updated.tariff(), entered_dataset=entered
            )
        return updated, VenueEdited(self.id, updated.version, entered_dataset=entered)
