"""Does the slider on What If still mean something in matches it has not seen? Older matches pick the setups, the newest ones count the fights.

The method was written down before any result was seen (docs/METHODOLOGY.md). Setups come from the oldest 80% of a league's matches, for every opponent,
map, side and part of the round, on an empty board. Only those where Safe and Risky differ count. In the newest 20% we count the rounds in which those agents were
seen in those places, and how often they were in the first fight from there on. The slider holds up in a league when Risky has the higher share and the whole 95% range is above zero.
"""

from collections import defaultdict
from dataclasses import replace
from datetime import datetime
from random import Random

from c9hack.analysis.board import OTHER, PARTS, Rounds
from c9hack.analysis.board_test import DRAWS, SEED
from c9hack.analysis.suggest import RISKS, by_count, options

SAFE, RISKY = RISKS[0], RISKS[-1]
Tally = dict[str, dict[int, list[int]]]  # match -> stop -> rounds in the first fight, rounds won, rounds seen there


def only(r: Rounds, some: int) -> Rounds:
    """The same map as if only these rounds had been played."""
    return replace(r, has=defaultdict(int, {k: v & some for k, v in r.has.items() if v & some}), reached={part: rounds & some for part, rounds in r.reached.items()})


def setups(older: Rounds, side: str, team: str, part: str) -> dict[int, list[tuple[str, int]]]:
    """Who stands where at each stop of the slider, against this opponent."""
    found, five, pools = options(older, side, team, part, [])
    return {risk: sorted((s.agent, s.zone) for s, _ in by_count(older, side, part, pools, found, [], five, risk) if s.kind == "seen") for risk in RISKS}


def tally(maps: dict[str, Rounds], cut: datetime) -> tuple[Tally, int, int]:
    """Counts for each match and stop, how many setups differ between the two ends, and how many there were."""
    out: Tally = defaultdict(lambda: {risk: [0, 0, 0] for risk in RISKS})
    differ = every = 0
    for r in maps.values():
        build = r.before(cut)
        older, scored = only(r, build), r.all & ~build
        for side, ours in OTHER.items():
            for team in sorted(k[2] for k in older.has if k[:2] == (side, "team")):
                for part in PARTS:
                    picks = setups(older, side, team, part) if older.reached[part] else {}
                    every += bool(picks and picks[0])
                    if not picks or picks[SAFE] == picks[RISKY]:
                        continue
                    differ += 1
                    for risk, places in picks.items():
                        for agent, zone in places:
                            seen = r.has.get((ours, "seen", agent, part, zone), 0) & r.reached[part] & scored
                            fights, won = seen & r.has.get((ours, "fought", agent, part), 0), seen & r.has.get((ours, "won"), 0)
                            for series, rounds in r.match.items():
                                if seen & rounds:
                                    for i, some in enumerate((fights, won, seen)):
                                        out[series][risk][i] += (some & rounds).bit_count()
    return out, differ, every


def share(rows: list[dict[int, list[int]]], risk: int, which: int = 0) -> float:
    seen = sum(row[risk][2] for row in rows)
    return sum(row[risk][which] for row in rows) / seen if seen else 0.0


def run(maps: dict[str, Rounds], cut: datetime) -> dict:
    """Score the slider once on the newest matches. The range draws whole matches again, because rounds of one match are alike."""
    found, differ, every = tally(maps, cut)
    rows, pick = list(found.values()), Random(SEED)
    gaps = sorted(share(drawn, RISKY) - share(drawn, SAFE) for drawn in (pick.choices(rows, k=len(rows)) for _ in range(DRAWS))) if rows else [0.0]
    low, high = gaps[round(len(gaps) * .025)], gaps[max(0, round(len(gaps) * .975) - 1)]
    return {"fights": {str(risk): round(share(rows, risk), 4) for risk in RISKS}, "won": {str(risk): round(share(rows, risk, 1), 4) for risk in RISKS},
            "low": round(low, 4), "high": round(high, 4), "matches": len(rows), "differ": differ, "of": every, "test_from": f"{cut:%Y-%m-%d}", "held": low > 0}
