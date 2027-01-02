"""Two abilities from two agents of one team, cast within 3 seconds of each other after the round starts.

Like the rest of Utility this browses every match, and is not checked in later ones. A pair is listed only by the rules for a habit: the team did it in 5 rounds
or more, and clearly more often than other teams in rounds where they had both agents too. Without that, Omen's smokes would seem to go with everything,
because he casts them so often. It says the casts were close in time. It does not say they were planned together, or that they work.
"""

import duckdb

from c9hack.analysis.filters import Filters, choose
from c9hack.analysis.screen import WINDOWS
from c9hack.analysis.tells import BASE_ROUNDS, BASE_TEAMS, MIN_TIMES, wilson_low
from c9hack.analysis.wording import nice

APART = 3  # seconds, at most

SOME = """
WITH t AS (SELECT turn, series_id, team_id, team_id = $team AS ours FROM turns
           WHERE side = $side AND map = $map AND (list_contains($mine, turn) OR team_id <> $team AND $patch IN ('', patch)))
"""
# Each player has one agent in a round, so a chosen player or agent must be one of the two.
BOTH = SOME + """SELECT ours, p.agent, q.agent, count(DISTINCT turn), count(DISTINCT series_id), count(DISTINCT team_id)
FROM t JOIN played p USING (turn) JOIN played q USING (turn)
WHERE p.agent <> q.agent AND (NOT ours OR $who IN ('', p.player_id, q.player_id)) GROUP BY ALL"""
NEAR = f"""FROM t JOIN used p USING (turn) JOIN used q USING (turn)
WHERE p.ability < q.ability AND p.agent <> q.agent AND p.win <> 'setup' AND q.win <> 'setup' AND round(abs(p.seconds - q.seconds), 3) <= {APART}
AND $ability IN ('', p.ability, q.ability) AND $agent IN ('', p.agent, q.agent) """
OTHERS = SOME + "SELECT p.ability, q.ability, count(DISTINCT turn) " + NEAR + "AND NOT ours GROUP BY ALL"
OURS = SOME + """SELECT p.ability, q.ability, p.agent, q.agent, turn, series_id, p.x, p.y, p.win, p.seconds, q.x, q.y, q.win, q.seconds
""" + NEAR + "AND ours AND $who IN ('', p.player_id, q.player_id) ORDER BY turn, p.seconds, q.seconds, p.x, q.x"


def combos(db: duckdb.DuckDBPyConnection, team: str, side: str, map_name: str, f: Filters) -> list[dict]:
    """The pairs that stand out, most unusual first. The filters narrow this team's rounds, and only the patch narrows the other teams'."""
    values = {"team": team, "side": side, "map": map_name, "patch": f.patch, "mine": choose(db, team, side, map_name, f)}
    both = {(ours, a, b): rest for ours, a, b, *rest in db.execute(BOTH, values | {"who": f.player}).fetchall()}
    chosen = values | {"ability": f.ability, "agent": f.agent}
    others = {(a, b): n for a, b, n in db.execute(OTHERS, chosen).fetchall()}
    found: dict[tuple, list[tuple]] = {}
    for a, b, agent_a, agent_b, *rest in db.execute(OURS, chosen | {"who": f.player}).fetchall():
        found.setdefault((a, b, agent_a, agent_b), []).append(rest)
    out = []
    for (a, b, agent_a, agent_b), pairs in found.items():
        rounds, (of, of_matches, _) = len({turn for turn, *_ in pairs}), both[True, agent_a, agent_b]
        base_of, _, base_teams = both.get((False, agent_a, agent_b), (0, 0, 0))
        if rounds < MIN_TIMES or base_of < BASE_ROUNDS or base_teams < BASE_TEAMS:
            continue
        base = others.get((a, b), 0)
        score = wilson_low(rounds, of) - base / base_of
        if score > 0:
            out.append((score, {
                "id": f"{a}+{b}", "abilities": [{"ability": nice(x), "agent": nice(agent)} for x, agent in ((a, agent_a), (b, agent_b))],
                "rounds": rounds, "of": of, "matches": len({series for _, series, *_ in pairs}), "of_matches": of_matches, "others": {"rounds": base, "of": base_of}, **_drawn(pairs)}))
    return [pair for _, pair in sorted(out, key=lambda p: (-p[0], -p[1]["rounds"], p[1]["id"]))]


def _drawn(pairs: list[tuple]) -> dict:
    """Each cast once, as [x, y, part of the round, turn, which of the two], and which casts go together."""
    number: dict[tuple, int] = {}
    links = []
    for turn, _, *both in pairs:
        links.append([number.setdefault((turn, which, *cast), len(number)) for which, cast in enumerate((both[:4], both[4:]))])
    return {"casts": [[round(x), round(y), WINDOWS.index(win), turn, which] for turn, which, x, y, win, _ in number], "links": links}
