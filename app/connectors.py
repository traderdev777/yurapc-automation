"""Pluggable multi-portal tender ingestion connectors (GeM, CPPP, IREPS, State, Defence)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Iterable

from app.data import SEED_TENDERS
from app.models import CompanyProfile, Tender


class BasePortalConnector(ABC):
    portal_name: str

    @abstractmethod
    def fetch(self, company: CompanyProfile) -> list[Tender]:
        """Fetch raw tenders matching OEM categories/keywords from the portal."""


class _SeedFilteredConnector(BasePortalConnector):
    def __init__(self, portal_name: str) -> None:
        self.portal_name = portal_name

    def fetch(self, company: CompanyProfile) -> list[Tender]:
        # In production, replace with portal API client / Playwright crawler + PDF BOQ parser.
        return [t for t in SEED_TENDERS if t.portal == self.portal_name]


class GeMConnector(_SeedFilteredConnector):
    def __init__(self) -> None:
        super().__init__("GeM")


class CPPPConnector(_SeedFilteredConnector):
    def __init__(self) -> None:
        super().__init__("CPPP")


class IREPSConnector(_SeedFilteredConnector):
    def __init__(self) -> None:
        super().__init__("IREPS")


class StateEProcureConnector(_SeedFilteredConnector):
    def __init__(self) -> None:
        super().__init__("State e-Procure")


class DefencePortalConnector(_SeedFilteredConnector):
    def __init__(self) -> None:
        super().__init__("Defence")


DEFAULT_CONNECTORS: list[BasePortalConnector] = [
    GeMConnector(),
    CPPPConnector(),
    IREPSConnector(),
    StateEProcureConnector(),
    DefencePortalConnector(),
]


def ingest_all_portals(
    company: CompanyProfile,
    connectors: Iterable[BasePortalConnector] = DEFAULT_CONNECTORS,
) -> list[Tender]:
    """Fetch, normalize, and deduplicate tenders by bid number across all portals."""
    seen: dict[str, Tender] = {}
    for conn in connectors:
        for tender in conn.fetch(company):
            seen[tender.bid_no] = tender
    return list(seen.values())
