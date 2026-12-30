"""The leagues and seasons we can read. Each has its own folder and database, so two can never be added together.

The first is the default. It is all that `c9hack demo` reads, and Prep, Cloud9 GC's totals and "other teams" come from it
unless a coach picks another.
"""

from dataclasses import dataclass, replace
from pathlib import Path

MINE = ".mine"  # ends the id of a league's copy that also holds the coach's own matches


@dataclass(frozen=True)
class League:
    id: str
    region: str
    year: str
    us: str | None = None  # the Cloud9 team that played in it, by GRID team id
    low_rate: bool = False  # positions recorded once a second instead of several times
    wider: str | None = None  # an earlier season a coach may add on the What If board. Only offered because our test found that it helps

    @property
    def name(self) -> str:
        return f"{self.region} {self.year}{' + yours' if self.mine else ''}"

    @property
    def mine(self) -> bool:
        return self.id.endswith(MINE)

    def has(self, event: str) -> bool:
        """Events are named like "Game Changers NA - Split 1 2026"."""
        return event.startswith(f"{self.region} - ") and event.endswith(self.year)

    def folder(self, derived: Path) -> Path:
        if self.mine:
            return derived / "imports" / self.id.removesuffix(MINE)
        return derived if self is LEAGUES[0] else derived / "leagues" / self.id


LEAGUES = (
    League("gc-na-2026", "Game Changers NA", "2026", us="3429", wider="gc-na-2025"),
    League("gc-br-2026", "Game Changers BR", "2026"),
    League("gc-emea-2026", "Game Changers EMEA", "2026"),
    League("gc-jpn-2026", "Game Changers JPN", "2026"),
    League("gc-kr-2026", "Game Changers KR", "2026"),
    League("gc-latam-2026", "Game Changers LATAM", "2026"),
    League("gc-na-2025", "Game Changers NA", "2025"),
    League("vct-americas-2025", "VCT Americas", "2025", us="79", low_rate=True),
)
DEFAULT = LEAGUES[0]
BY_ID = {league.id: league for league in LEAGUES}


def with_mine(league: League) -> League:
    """The league's copy that a coach's imported matches go in. The league itself never changes."""
    return replace(league, id=league.id + MINE)


def without_mine(league: League) -> League:
    return BY_ID[league.id.removesuffix(MINE)]


def find(name: str) -> League | None:
    league = BY_ID.get(name.removesuffix(MINE))
    return with_mine(league) if league and name.endswith(MINE) else league
