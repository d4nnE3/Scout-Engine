"""A tiny made-up feed for tests. No real match data."""

from datetime import datetime, timedelta

T0 = datetime.fromisoformat("2026-01-01T00:00:00+00:00")
RED, BLUE = "100", "200"


def player(pid: str, agent: str, items=(), status="active") -> dict:
    return {
        "id": pid,
        "name": f"player{pid}",
        "participationStatus": status,
        "character": {"id": agent} if status == "active" else {"id": ""},
        "inventory": {"items": [{"id": i} for i in items]},
        "position": {"x": 1.0, "y": 2.0},
    }


class Feed:
    """Builds envelopes the way GRID does: an undo reuses the correlationId of its original."""

    def __init__(self, game: str = "g1", red_side: str = "attacker"):
        self.game, self.red_side, self.lines, self.n = game, red_side, [], 0
        self.add("grid-started-feed", "GRID", "s", at=0)

    def add(self, kind, actor, target, at, state=None, corr=None, game=None, event_id=None, full=False) -> str:
        self.n += 1
        corr = corr or f"c{self.n}"
        self.lines.append(
            {
                "occurredAt": (T0 + timedelta(seconds=at)).isoformat(),
                "correlationId": corr,
                "events": [
                    {
                        "id": event_id or f"e{self.n}",
                        "type": kind,
                        "includesFullState": full,
                        "actor": {"id": actor, "state": state or {}},
                        "target": {"id": target},
                        "seriesState": {"games": [game or {"id": self.game}]},
                    }
                ],
            }
        )
        return corr

    def full_game(self) -> dict:
        other = "defender" if self.red_side == "attacker" else "attacker"
        return {
            "id": self.game,
            "sequenceNumber": 1,
            "map": {
                "name": "testmap",
                "bounds": {"min": {"x": -10, "y": -10}, "max": {"x": 10, "y": 10}},
            },
            "teams": [
                {
                    "id": RED,
                    "name": "Red",
                    "side": self.red_side,
                    "loadoutValue": 5000,
                    "players": [player("1", "kay/o", ["operator"]), player("9", "", status="inactive")],
                },
                {
                    "id": BLUE,
                    "name": "Blue",
                    "side": other,
                    "loadoutValue": 4000,
                    "players": [player("2", "cypher")],
                },
            ],
        }

    def start(self, number, at) -> str:
        return self.add("game-started-round", self.game, f"round-{number}", at)

    def live(self, number, at) -> str:
        state = {"id": f"round-{number}", "sequenceNumber": number}
        return self.add(
            "round-ended-freezetime", f"round-{number}", "freezetime-1", at, state, game=self.full_game()
        )

    def cast(self, pid, ability, at, event_id=None) -> str:
        state = {"game": {"position": {"x": 3.0, "y": 4.0}}}
        return self.add("player-used-ability", pid, ability, at, state, event_id=event_id)

    def won(self, number, team, at) -> str:
        state = {"round": {"winType": "bombDefused"}}
        return self.add("team-won-round", team, f"round-{number}", at, state)

    def seen(self, at, x, items=None, kind="game-set-gameClock", worth=5700) -> str:
        """An event showing player 1 at x. With `items`, it is a full snapshot of what they hold."""
        game = self.full_game()
        for p in (p for t in game["teams"] for p in t["players"] if p["id"] == "1"):
            p["position"] = {"x": x, "y": 2.0}
            p["inventory"] = {"items": [{"id": i} for i in items or ()]}
            p["loadoutValue"] = worth
        state = {"game": {"position": {"x": 0.0, "y": 0.0}}}
        return self.add(kind, "2", "round-1", at, state, game=game, full=items is not None)

    def hit(self, gun, at) -> None:
        """Player 1 damages player 2."""
        self.add("player-damaged-player", "1", "2", at, game=self.full_game())
        actor = self.lines[-1]["events"][0]["actor"]
        actor["stateDelta"] = {"round": {"damageDealtSources": [{"source": {"name": gun}}]}}

    def kill(self, victim, at) -> str:
        """As in the real feed, the victim's loadout is already worth nothing in the kill event."""
        game = self.full_game()
        for p in (p for t in game["teams"] for p in t["players"]):
            p["loadoutValue"] = 0 if p["id"] == victim else 5700
        return self.add("player-killed-player", "2", victim, at, game=game)

    def killed(self, killer, victim, at, gun="vandal", spots=((1.0, 2.0), (3.0, 4.0)), kind="player-killed-player") -> str:
        """A kill with its weapon and where both players stood."""
        corr = self.add(kind, killer, victim, at, game=self.full_game())
        event = self.lines[-1]["events"][0]
        for name, spot in zip(("actor", "target"), spots, strict=True):
            event[name]["state"] = {"game": {"position": spot and {"x": spot[0], "y": spot[1]}}}
        event["actor"]["stateDelta"] = {"round": {"weaponKills": {gun: 1} if gun else {}}}
        return corr

    def undo(self, kind, actor, target, corr, at) -> None:
        self.add(kind.replace("-", "-!", 1), actor, target, at, corr=corr)
