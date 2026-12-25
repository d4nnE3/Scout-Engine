"""Who won what: Cloud9's results, every opponent's record, and one match round by round.

Counts come from maps we read in full. A match GRID marked invalid is never counted, but it is always listed.
"""

import re
from collections import Counter, defaultdict

import duckdb

from c9hack.analysis.kills import not_counted, scoreboard
from c9hack.analysis.wording import SIDE, day, nice, player_name
from c9hack.config import OUR_TEAMS

WON_BY = {"opponentEliminated": "elimination", "bombExploded": "spike exploded", "bombDefused": "spike defused", "timeExpired": "time ran out"}


def initials(name: str) -> str:
    """What goes on a team's plain tile, because we never show team logos."""
    words = [w for w in re.findall(r"[^\W_]+", name) if w.upper() != "GC"]
    if len(words) == 1 and (numbered := re.fullmatch(r"([^\W\d_])[^\W\d_]*(\d+)", words[0])):
        return f"{numbered[1].upper()}{numbered[2]}"  # Cloud9 is C9
    if len(words) < 2:
        return name if len(name) < 4 else (words or [name])[0][:2].upper()
    return "".join(w if w.isdigit() else w[0].upper() for w in words)[:4]


def team_names(db: duckdb.DuckDBPyConnection) -> dict[str, list[str]]:
    """Every name each team has used, newest first. The id stays the same when the name changes."""
    out: dict[str, list[str]] = defaultdict(list)
    for team, name in db.execute(
        "SELECT team_id, name FROM teams JOIN matches USING (series_id) GROUP BY 1, 2 ORDER BY max(scheduled_start) DESC, 2"
    ).fetchall():
        out[team].append(name)
    return dict(out)


def results(db: duckdb.DuckDBPyConnection, team: str) -> list[dict]:
    """One team's matches, newest first. `won` is None when neither team won more maps."""
    out: dict[str, dict] = {}
    for series, event, stage, at, number, map_name, score, against, won, other, name in db.execute(
        "SELECT m.series_id, m.event, m.stage, m.scheduled_start, g.number, g.map, t.score, o.score, t.won, o.team_id, o.name "
        "FROM teams t JOIN teams o ON (o.series_id, o.game_id) = (t.series_id, t.game_id) AND o.team_id <> t.team_id "
        "JOIN games g ON (g.series_id, g.game_id) = (t.series_id, t.game_id) JOIN matches m ON m.series_id = t.series_id "
        "WHERE t.team_id = ? ORDER BY m.scheduled_start DESC, m.series_id, g.number", [team]
    ).fetchall():
        match = out.setdefault(series, {"id": series, "event": event, "stage": stage, "date": day(at), "order": at.timestamp(), "maps": [],
                                        "opponent": {"id": other, "name": name, "initials": initials(name), "us": other in OUR_TEAMS}})
        match["maps"].append({"number": number, "map": map_name, "score": score, "against": against, "won": won})
    for match in out.values():
        wins = sum(m["won"] for m in match["maps"])
        losses = len(match["maps"]) - wins
        match |= {"maps_won": wins, "maps_lost": losses, "won": None if wins == losses else wins > losses}
    return list(out.values())


def tally(matches: list[dict]) -> dict:
    """Matches and maps, won and lost."""
    maps = [m for match in matches for m in match["maps"]]
    return {"played": len(matches), "won": sum(m["won"] is True for m in matches), "lost": sum(m["won"] is False for m in matches),
            "maps_won": sum(m["won"] for m in maps), "maps": len(maps)}


def by_map(matches: list[dict]) -> list[dict]:
    """Most played first."""
    played, won = Counter(), Counter()
    for m in (m for match in matches for m in match["maps"]):
        played[m["map"]] += 1
        won[m["map"]] += m["won"]
    return [{"map": name, "won": won[name], "played": n} for name, n in sorted(played.items(), key=lambda kv: (-kv[1], -won[kv[0]], kv[0]))]


def sides(db: duckdb.DuckDBPyConnection, team: str) -> dict[str, dict]:
    """Rounds won on each side, with the side taken from each round."""
    found = {side: {"rounds": won, "of": n} for side, won, n in db.execute(
        "SELECT side, count(*) FILTER (winner = team_id), count(*) FROM round_teams JOIN rounds USING (series_id, game_id, round) "
        "WHERE team_id = ? GROUP BY 1", [team]).fetchall()}
    return {word: found.get(raw, {"rounds": 0, "of": 0}) for raw, word in SIDE.items()}


def left_out(db: duckdb.DuckDBPyConnection, names: list[str]) -> list[dict]:
    """Matches this team is listed in that we could not use. They have only a title, so they are found by name."""
    rows = db.execute(
        "SELECT m.scheduled_start, m.title, coalesce(max(s.why) FILTER (s.what = 'match'), 'no usable map') "
        "FROM matches m LEFT JOIN skipped s USING (series_id) WHERE NOT m.used GROUP BY ALL ORDER BY 1 DESC").fetchall()
    return [{"date": day(at), "title": title, "why": why} for at, title, why in rows if set(title.split(" vs ")) & set(names)]


def tough(matches: list[dict]) -> list[dict]:
    """Opponents who beat this team, hardest first: most matches lost, then most maps behind, then most rounds behind."""
    met: dict[str, list[dict]] = defaultdict(list)
    for match in matches:
        met[match["opponent"]["id"]].append(match)

    def behind(found: list[dict]) -> tuple:
        lost = [m for m in found if m["won"] is False]
        maps = [m for match in found for m in match["maps"]]
        return (-len(lost), sum(m["maps_won"] - m["maps_lost"] for m in found), sum(m["score"] - m["against"] for m in maps))

    beaten_by = [found for found in met.values() if any(m["won"] is False for m in found)]
    return [{"opponent": found[0]["opponent"], "lost": sum(m["won"] is False for m in found), "of": len(found), "matches": found}
            for found in sorted(beaten_by, key=behind)]


def event_words(events: list[str]) -> str:
    """'Game Changers NA - Split 1 2026' and '... Split 2 2026' become 'Game Changers NA 2026 (Split 1, Split 2)'."""
    grouped: dict[str, list[str]] = {}
    for event in events:
        parts = re.fullmatch(r"(.+?) - (.+) (\d{4})", event)
        grouped.setdefault(f"{parts[1]} {parts[3]}" if parts else event, []).extend([parts[2]] if parts else [])
    return "; ".join(f"{name} ({', '.join(stages)})" if stages else name for name, stages in grouped.items())


def covers(matches: list[dict]) -> dict:
    """Which events and dates a total comes from, so nobody has to guess."""
    if not matches:
        return {"events": "", "from": None, "to": None}
    return {"events": event_words(list(dict.fromkeys(m["event"] for m in reversed(matches)))), "from": matches[-1]["date"], "to": matches[0]["date"]}


def everything(db: duckdb.DuckDBPyConnection) -> dict:
    """What all the matches we hold cover, for pages about more than one team."""
    first, last, n = db.execute("SELECT min(scheduled_start), max(scheduled_start), count(*) FROM matches WHERE used").fetchone()
    events = [e for (e,) in db.execute("SELECT event FROM matches WHERE used GROUP BY 1 ORDER BY min(scheduled_start)").fetchall()]
    return {"events": event_words(events), "from": first and day(first), "to": last and day(last), "matches": n}


def dashboard(db: duckdb.DuckDBPyConnection) -> dict:
    """How Cloud9 is doing. The two Cloud9 teams are never added together, so this is the one we have matches for."""
    names = team_names(db)
    ours = [t for t in names if t in OUR_TEAMS]
    newest = db.execute("SELECT max(scheduled_start) FROM matches WHERE used").fetchone()[0]
    until = f"{newest:%B} {newest.day}, {newest.year}" if newest else None
    if not ours:
        return {"team": None, "data_until": until, "newest": newest and newest.date()}
    found = results(db, ours[0])
    return {
        "team": {"id": ours[0], "name": names[ours[0]][0]}, "data_until": until, "newest": newest and newest.date(), "covers": covers(found), "record": tally(found),
        "maps": by_map(found), "sides": sides(db, ours[0]), "tough": tough(found), "matches": found,
        "left_out": left_out(db, names[ours[0]]),
    }


def _head(team: str, names: list[str]) -> dict:
    return {"id": team, "name": names[0], "was": names[1:], "initials": initials(names[0]), "us": team in OUR_TEAMS}


def opponents(db: duckdb.DuckDBPyConnection) -> list[dict]:
    """Every team but ours. Those Cloud9 has met come first, newest meeting first, then the teams we know most about."""
    out = []
    for team, names in team_names(db).items():
        if team not in OUR_TEAMS:
            found = results(db, team)
            out.append({**_head(team, names), "record": tally(found), "met": [m for m in found if m["opponent"]["us"]]})
    return sorted(out, key=lambda t: (not t["met"], -t["met"][0]["order"] if t["met"] else 0, -t["record"]["played"], t["name"].casefold()))


def opponent(db: duckdb.DuckDBPyConnection, team: str) -> dict | None:
    """One team's record and every match, newest first. None when we have no match for it."""
    names = team_names(db).get(team)
    if not names:
        return None
    found = results(db, team)
    return {**_head(team, names), "covers": covers(found), "record": tally(found), "maps": by_map(found), "sides": sides(db, team),
            "met": [m for m in found if m["opponent"]["us"]], "matches": found, "left_out": left_out(db, names)}


def match(db: duckdb.DuckDBPyConnection, series: str) -> dict | None:
    """One match, map by map and round by round. None when we do not hold it."""
    head = db.execute("SELECT event, stage, scheduled_start FROM matches WHERE series_id = ? AND used", [series]).fetchone()
    if not head:
        return None
    games: dict[str, dict] = {}
    teams: dict[str, dict] = {}
    for game, number, map_name, patch, team, name, score, won in db.execute(
        "SELECT game_id, g.number, g.map, g.patch, t.team_id, t.name, t.score, t.won FROM games g JOIN teams t USING (series_id, game_id) "
        "WHERE series_id = ? ORDER BY g.number, t.name", [series]
    ).fetchall():
        entry = games.setdefault(game, {"number": number, "map": map_name, "patch": patch, "winner": None, "teams": {}, "rounds": []})
        entry["teams"][team] = {"score": score, "attack": {"rounds": 0, "of": 0}, "defense": {"rounds": 0, "of": 0}, "players": []}
        teams.setdefault(team, _head(team, [name]) | {"maps_won": 0})
        if won:
            entry["winner"] = team
            teams[team]["maps_won"] += 1
    for game, number, winner, how, planted, team, side in db.execute(
        "SELECT game_id, round, winner, win_type, planted, team_id, side FROM rounds JOIN round_teams USING (series_id, game_id, round) "
        "WHERE series_id = ? ORDER BY game_id, round", [series]
    ).fetchall():
        entry = games[game]
        if not entry["rounds"] or entry["rounds"][-1]["round"] != number:
            entry["rounds"].append({"round": number, "winner": winner, "how": WON_BY.get(how, how), "planted": planted, "attack": None})
        if side == "attacker":
            entry["rounds"][-1]["attack"] = team
        half = entry["teams"][team][SIDE[side]]
        half["of"] += 1
        half["rounds"] += winner == team
    scores, others = scoreboard(db, series), not_counted(db, series)
    for game, entry in games.items():
        entry["not_counted"] = others[game]
    names: dict[str, str] = {}  # the newest name, as every other page shows
    for game, team, player, agent in db.execute(
        "SELECT game_id, team_id, player_id, mode(agent) FROM round_players WHERE series_id = ? GROUP BY 1, 2, 3 ORDER BY 3", [series]
    ).fetchall():
        name = names.setdefault(player, player_name(db, player))
        games[game]["teams"][team]["players"].append({"id": player, "name": name, "agent": nice(agent), **scores[game, player]})
    for side in (s for g in games.values() for s in g["teams"].values()):
        side["players"].sort(key=lambda p: (-p["kills"], p["deaths"], p["name"].casefold()))
    event, stage, at = head
    return {"id": series, "event": event, "stage": stage, "date": day(at), "teams": list(teams.values()), "games": list(games.values())}
