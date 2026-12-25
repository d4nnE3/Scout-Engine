"""One match on one map, round by round: what each team carried, and when a team had the Operator (or Odin).

Loadout is the gear a team carries when the round goes live. It is not money in the bank.
"""

import duckdb

from c9hack.analysis.filters import Filters
from c9hack.analysis.kills import pistols
from c9hack.analysis.record import SIDE, WON_BY, day, initials
from c9hack.analysis.wording import nice, player_name

PLAYERS = 5  # the data gives a team total, so "per player" is that total divided by five
LEVELS = ((3900, "Full buy"), (2600, "Half buy"), (1500, "Eco"))  # our own cut-offs, per player. Below the last is a save.


def level(each: float, pistol: bool) -> str:
    """Everyone starts a pistol round with almost nothing, so a low loadout there is not a choice to save."""
    return "Pistol round" if pistol else next((name for least, name in LEVELS if each >= least), "Save")


def brought(rounds: list[dict], side: str) -> dict:
    """On one side: rounds the weapon was there when the team could afford a full buy, and when it could not."""
    out = {name: {"rounds": 0, "of": 0} for name in ("full", "less")}
    for r in rounds:
        if r["side"] == side:
            count = out["full" if r["ours"]["each"] >= LEVELS[0][0] else "less"]
            count["of"] += 1
            count["rounds"] += any(x["chosen"] for x in r["holders"])
    return out


def timeline(db: duckdb.DuckDBPyConnection, series: str, map_name: str, team: str, weapon: str, f: Filters) -> dict | None:
    """Every round of the map, both sides. None when the team did not play this map in this match.

    Everyone who held the weapon is named, on both teams. `chosen` marks this team's holders that fit the player and agent
    filters, counted the way `operator` counts them, so the marks on one side add up to that match's row in the table.
    """
    rows = db.execute(
        "SELECT r.game_id, r.round, us.side, us.loadout, them.loadout, r.winner = us.team_id, r.win_type, m.scheduled_start, them.team_id, n.name "
        "FROM round_teams us JOIN round_teams them ON (them.series_id, them.game_id, them.round) = (us.series_id, us.game_id, us.round) "
        "AND them.team_id <> us.team_id JOIN rounds r ON (r.series_id, r.game_id, r.round) = (us.series_id, us.game_id, us.round) "
        "JOIN games g ON (g.series_id, g.game_id) = (us.series_id, us.game_id) JOIN matches m ON m.series_id = us.series_id "
        "JOIN teams n ON (n.series_id, n.game_id, n.team_id) = (them.series_id, them.game_id, them.team_id) "
        "WHERE us.series_id = ? AND g.map = ? AND us.team_id = ? ORDER BY r.round", [series, map_name, team]
    ).fetchall()
    if not rows:
        return None
    holders: dict[tuple[int, bool], list[dict]] = {}
    for number, mine, player, agent in db.execute(
        "SELECT h.round, team_id = ?, h.player_id, p.agent FROM holds h JOIN games g USING (series_id, game_id) "
        "JOIN round_players p USING (series_id, game_id, round, team_id, player_id) "
        "WHERE series_id = ? AND g.map = ? AND weapon = ? ORDER BY 1, 3", [team, series, map_name, weapon]
    ).fetchall():
        fits = mine and f.player in ("", player) and f.agent in ("", agent)
        holders.setdefault((number, mine), []).append({"id": player, "player": player_name(db, player), "agent": nice(agent), "chosen": fits})

    game, both = rows[0][0], pistols(db)

    def gear(total: int, number: int) -> dict:
        each = total / PLAYERS
        return {"total": total, "each": round(each), "level": level(each, (game, number) in both)}

    *_, at, other, name = rows[0]
    rounds = [{"round": number, "side": SIDE[side], "ours": gear(ours, number), "theirs": gear(theirs, number), "won": won, "how": WON_BY.get(how, how),
               "holders": holders.get((number, True), []), "their_holders": holders.get((number, False), [])}
              for _, number, side, ours, theirs, won, how, *_ in rows]
    return {
        "id": series, "date": day(at), "opponent": {"id": other, "name": name, "initials": initials(name)},
        "levels": [{"least": least, "name": words} for least, words in LEVELS],
        "rounds": rounds, "brought": {side: brought(rounds, side) for side in SIDE.values()},
    }
