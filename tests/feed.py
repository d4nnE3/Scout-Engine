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

    def add(self, kind, actor, target, at, state=None, corr=None, game=None, event_id=None) -> str:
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

    def undo(self, kind, actor, target, corr, at) -> None:
        self.add(kind.replace("-", "-!", 1), actor, target, at, corr=corr)
