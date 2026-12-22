"""Draw one team's repeated cast spots on one map as a single local HTML page.

The ground is where players were seen in this match. It is our own drawing, not Riot's minimap.
"""

from html import escape
from statistics import median

from c9hack.analysis.spots import (
    ENOUGH_ROUNDS,
    ENOUGH_TIMES,
    SQUARE_CM,
    WORTH_SHOWING,
    Spot,
    busiest_per_square,
    find_spots,
    middle_half,
    rounds_with_neighbours,
    side_rounds,
    usable_casts,
)
from c9hack.config import APP_NAME, OUR_TEAMS
from c9hack.pipeline.match import GROUND_CM, Match, Round

SIDE_WORD = {"attacker": "attack", "defender": "defense"}
SHOWN = 5


def nice(raw_id: str) -> str:
    return raw_id.replace("-", " ").capitalize()


def when(spot: Spot) -> str:
    low, high = (f"{abs(s):.0f}s" for s in middle_half([c.seconds for c in spot.casts]))
    span = low if low == high else f"{low} to {high}"
    where = "before the round went live" if spot.phase == "setup" else "into the round"
    return f"{'' if len(spot.casts) < 4 else 'Middle half of casts '}{span} {where}".capitalize()


def counted(n: int, word: str) -> str:
    return f"{n} {word}" if n == 1 else f"{n} {word}s"


class Frame:
    """Game units to drawing units: +y goes right and +x goes up. Fits the ground, squares and badges."""

    def __init__(self, ground: set[tuple[int, int]], squares: set[tuple[int, int]], pad: int = 300):
        boxes = [(x * GROUND_CM, y * GROUND_CM, GROUND_CM) for x, y in ground]
        boxes += [(x * SQUARE_CM, y * SQUARE_CM, SQUARE_CM) for x, y in squares]
        self.top = max(x + size for x, _, size in boxes) + pad
        self.left = min(y for _, y, _ in boxes) - pad
        self.height = self.top - min(x for x, _, _ in boxes) + pad
        self.width = max(y + size for _, y, size in boxes) + pad - self.left

    def point(self, x: float, y: float) -> tuple[int, int]:
        return round(y - self.left), round(self.top - x)

    def square(self, ix: int, iy: int, size: int) -> tuple[int, int]:
        """Top-left corner of a grid square."""
        return self.point((ix + 1) * size, iy * size)


def _ground_svg(frame: Frame, ground: set[tuple[int, int]], rounds: list[Round]) -> str:
    size = GROUND_CM + 4  # tiny overlap hides seams
    parts = ['<g class="ground">']
    for ix, iy in sorted(ground):
        x, y = frame.square(ix, iy, GROUND_CM)
        parts.append(f'<rect x="{x}" y="{y}" width="{size}" height="{size}"/>')
    parts.append("</g>")
    for r in rounds:
        if r.planted_at:
            x, y = frame.point(*r.planted_at)
            parts.append(f'<path class="plant" d="M{x - 90} {y}h180M{x} {y - 90}v180"/>')
    for side in SIDE_WORD:
        spots = [p for r in rounds for p in r.start_spots.get(side, [])]
        if spots:
            x, y = frame.point(median(p[0] for p in spots), median(p[1] for p in spots))
            x = min(max(x, 1000), frame.width - 1000)
            parts.append(f'<text class="start" x="{x}" y="{y}">{side.capitalize()}s start</text>')
    return "".join(parts)


def _heat_svg(frame: Frame, spots: list[Spot], shown: list[Spot], total: int) -> str:
    parts, numbers = [], []
    rank = {id(s): i for i, s in enumerate(shown, 1)}
    marks: dict[tuple[int, int], int] = {}
    shared = {s.square: " ".join(str(rank[id(o)]) for o in shown if o.square == s.square) for s in shown}
    for square, spot in busiest_per_square(spots).items():
        x, y = frame.square(*square, SQUARE_CM)
        n = len(spot.rounds)
        parts.append(
            f'<g><title>{escape(nice(spot.ability))}: {n}/{len(spot.eligible)} rounds</title>'
            f'<rect class="heat" x="{x}" y="{y}" width="{SQUARE_CM}" height="{SQUARE_CM}" '
            f'fill-opacity="{0.10 + 0.80 * n / total:.2f}"/>'
            "</g>"
        )
        numbers.append(
            f'<text class="n" data-in="{shared.get(square, "")}" x="{x + SQUARE_CM // 2}" y="{y + 560}">{n}</text>'
        )
    dots, tags = [], []
    for spot in shown:
        x, y = frame.square(*spot.square, SQUARE_CM)
        offset = marks.get(spot.square, 0)
        marks[spot.square] = offset + 1
        k = rank[id(spot)]
        cx, cy = x + 130 + offset * 270, y - 130  # sits on top of its square, clear of number and dots
        circles = "".join(
            f'<circle class="{spot.phase}" cx="{px}" cy="{py}" r="55"/>'
            for c in spot.casts
            for px, py in [frame.point(c.x, c.y)]
        )
        if not offset:
            parts.append(
                f'<rect class="outline" x="{x}" y="{y}" width="{SQUARE_CM}" height="{SQUARE_CM}"/>'
            )
        dots.append(
            f'<g class="pick" data-k="{k}"><rect class="ring" x="{x}" y="{y}" width="{SQUARE_CM}" '
            f'height="{SQUARE_CM}"/>{circles}'
            f'<text class="own" x="{x + 30 + shared[spot.square].count(" ") * 270 + 270}" y="{y - 60}">'
            f"{len(spot.rounds)}/{len(spot.eligible)}</text></g>"
        )
        tags.append(
            f'<g class="mark" data-k="{k}"><circle class="tag" cx="{cx}" cy="{cy}" r="130"/>'
            f'<text class="k" x="{cx}" y="{cy + 66}">{k}</text></g>'
        )
    return "".join(parts + numbers + dots + tags)


def _card(k: int, spot: Spot, rounds: list[Round], spots: list[Spot]) -> str:
    hit = set(spot.rounds)
    strip = "".join(
        f'<span class="{"on" if r.number in hit else "off"}">{r.number}</span>' for r in rounds
    )
    few = "" if len(hit) >= ENOUGH_TIMES else f'<p class="few">Under {ENOUGH_TIMES} rounds: a lead to check</p>'
    if spot.agent == "astra":
        few += '<p class="wider">Astra casts from a distance: this is only where the player stood</p>'
    wider = len(rounds_with_neighbours(spot, spots))
    if wider > len(hit):
        few += f'<p class="wider">Counting touching squares too: {wider}/{len(spot.eligible)} rounds</p>'
    return (
        f'<li><button data-k="{k}" aria-pressed="{"true" if k == 1 else "false"}">'
        f'<span class="head"><span class="rank">{k}</span><span class="name">{escape(nice(spot.ability))}'
        f'<small>{escape(nice(spot.agent))}</small></span></span>'
        f'<span class="count"><b>{len(hit)}/{len(spot.eligible)}</b> rounds, {counted(len(spot.casts), "cast")}</span>'
        f'<span class="when">{escape(when(spot))}</span>'
        f'<span class="strip" aria-label="Rounds {", ".join(map(str, spot.rounds))}">{strip}</span>{few}'
        "</button></li>"
    )


def _weapon_line(rounds: list[Round], team_id: str) -> str:
    parts = []
    for weapon in ("operator", "odin"):
        held = [r for r in rounds if r.holders(team_id, weapon)]
        who = sorted({p.name for r in held for p in r.holders(team_id, weapon)})
        names = f" ({escape(', '.join(who))})" if who else ""
        parts.append(f"{weapon.capitalize()} held at round start: <b>{len(held)}/{len(rounds)} rounds</b>{names}")
    return "<br>".join(parts)


def evidence_note(total: int, matches: int = 1) -> tuple[str, str]:
    """(label, explanation) for how far this much data can be trusted."""
    if total < ENOUGH_ROUNDS:
        return "Thin evidence", f"Only {counted(total, 'round')} from {counted(matches, 'match')}. Do not plan around this alone."
    return "One match only", f"{counted(total, 'round')}. Not checked against later matches or other teams yet."


def render(match: Match, map_name: str, team_id: str, side: str, low_rate: bool = False) -> str:
    rounds = side_rounds(match.rounds, map_name, team_id, side)
    if not rounds:
        raise ValueError(f"No {SIDE_WORD[side]} rounds for team {team_id} on {map_name}")
    all_casts = [c for c in match.casts if (c.map, c.team_id, c.side) == (map_name, team_id, side)]
    casts = usable_casts(match.casts, map_name, team_id, side)
    spots = find_spots(casts, rounds, team_id)
    shown = [s for s in spots if len(s.rounds) >= WORTH_SHOWING][:SHOWN]
    ours = team_id in OUR_TEAMS
    names = rounds[0].team_names
    opponent = next(name for t, name in names.items() if t != team_id)
    ground = match.ground[rounds[0].game_id]
    frame = Frame(ground, {s.square for s in spots})
    label, note = evidence_note(len(rounds))
    if low_rate:
        note += " Older, less precise data: positions were sampled once a second."
    title = f"{names[team_id]} on {nice(map_name)}, {SIDE_WORD[side]}"
    left_out = len(all_casts) - len(casts)
    void = [str(r.number) for r in match.no_winner if r.game_id == rounds[0].game_id]
    void_note = f" Not counted because nobody won them: round {', '.join(void)}." if void else ""
    cards = "".join(_card(k, s, rounds, spots) for k, s in enumerate(shown, 1)) or (
        f"<li>No ability was cast from the same square in {WORTH_SHOWING} or more rounds.</li>"
    )
    svg = (
        f'<svg viewBox="0 0 {frame.width} {frame.height}" role="img" '
        f'aria-label="Map of cast spots for {escape(title)}">'
        f"{_ground_svg(frame, ground, rounds)}{_heat_svg(frame, spots, shown, len(rounds))}</svg>"
    )
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width">
<title>{escape(title)} | {APP_NAME}</title><style>{CSS}</style></head><body class="{'us' if ours else 'them'}">
<header><h1>{escape(title)}</h1>
<p>{counted(len(rounds), "round")}, 1 map, 1 match vs {escape(opponent)} (series {escape(match.series_id)})</p>
<p class="evidence"><b>{label}.</b> {note}</p></header>
<main><section class="map">{svg}
<p class="key">Each square is 8 m wide. Its number is the rounds, out of {len(rounds)}, for its most repeated
ability, with setup and live casts counted apart. Dots: the selected spot's casts, hollow if before the round went live.
+ is a spike plant. Shaded ground is where players were seen in this match.</p></section>
<section class="side"><h2>Most repeated casts, by where they were cast from</h2><ol>{cards}</ol>
<p class="weapons">{_weapon_line(rounds, team_id)}</p>
<p class="foot">{len(casts)} casts counted. {left_out} left out: cast after the round was won, or no position.{void_note}
Setup times include any timeout. Spots show where the player stood when casting. The data does not say where the ability ended up.</p></section></main>
<script>{SCRIPT}</script></body></html>
"""


CSS = """
:root{--ground:#0f1317;--panel:#171e25;--raised:#212c36;--line:#33414d;--text:#eef2f4;--muted:#9aa8b3;
--thin:#dba83f}
.them{--team:#e5535a}.us{--team:#56b0e6}
*{box-sizing:border-box}body{margin:0;background:var(--ground);color:var(--text);
font:15px/1.4 Barlow,"Avenir Next","Segoe UI",sans-serif;font-variant-numeric:tabular-nums}
header{display:grid;grid-template-columns:1fr auto;gap:0 24px;padding:12px 16px 8px}p{margin:0}
h1{font:600 30px/1.1 "Barlow Condensed","Avenir Next Condensed","Arial Narrow",sans-serif;margin:0}
header p{color:var(--muted);grid-column:1}header .evidence{grid-column:2;grid-row:1/3;max-width:440px;align-self:center;
color:var(--text);border-left:3px solid var(--thin);padding-left:10px}.evidence b{color:var(--thin)}
main{display:grid;grid-template-columns:minmax(0,2fr) minmax(330px,1fr);gap:8px;padding:0 16px 16px}
.map,.side{background:var(--panel);border-radius:6px;padding:10px}
svg{display:block;width:100%;height:calc(100vh - 170px);min-height:480px}
.ground rect{fill:#26323c}.plant{stroke:var(--text);stroke-width:26;fill:none}
.start{fill:var(--muted);font-size:240px;text-anchor:middle}.heat{fill:var(--team)}
.n{fill:var(--text);font-size:290px;font-weight:600;text-anchor:middle;paint-order:stroke;stroke:#0f1317;stroke-width:60;pointer-events:none}
.outline,.ring{fill:none;stroke:var(--text);stroke-width:14}.ring{stroke-width:44}
.pick{display:none;pointer-events:none}.pick.sel{display:block}.mark{cursor:pointer}
.live{fill:var(--text);stroke:var(--ground);stroke-width:18}.setup{fill:var(--ground);stroke:var(--text);stroke-width:26}
.tag{fill:var(--ground);stroke:var(--text);stroke-width:20}.k{fill:var(--text);font-size:190px;font-weight:700;text-anchor:middle}
.mark.sel .tag{fill:var(--text)}.mark.sel .k{fill:var(--ground)}
.own{fill:var(--text);font-size:230px;font-weight:700;paint-order:stroke;stroke:#0f1317;stroke-width:60}
.n.hide{display:none}
.key,.foot{color:var(--muted);font-size:14px;margin-top:8px}
h2{font:600 20px/1.2 "Barlow Condensed","Avenir Next Condensed","Arial Narrow",sans-serif;margin:0 0 8px}
ol{list-style:none;margin:0;padding:0;display:grid;gap:8px}
button{all:unset;box-sizing:border-box;display:grid;grid-template-columns:1fr auto;gap:2px 10px;width:100%;
padding:8px 12px;background:var(--raised);border-radius:6px;cursor:pointer}
button:focus-visible{outline:2px solid var(--text);outline-offset:1px}
button[aria-pressed=true]{background:#2c3a46;clip-path:polygon(0 0,calc(100% - 14px) 0,100% 14px,100% 100%,0 100%)}
button[aria-pressed=true]:focus-visible{clip-path:none}
.rank{display:inline-block;width:22px;font-weight:700}.name{font-weight:600}.name small{color:var(--muted);font-size:14px;margin-left:6px;font-weight:400}
.count b{font-size:22px;line-height:1}[aria-pressed=true] .count b{font:600 44px/1 "Barlow Condensed","Avenir Next Condensed","Arial Narrow",sans-serif}
.when,.strip,.few,.wider{grid-column:1/-1}.wider{font-size:14px}.when{color:var(--muted)}.few{color:var(--thin);font-size:14px}
.strip{display:flex;flex-wrap:wrap;gap:2px}.strip span{width:22px;font-size:13px;line-height:20px;text-align:center;border-radius:2px}
.on{background:var(--team);color:#0f1317;font-weight:700}.off{color:var(--muted);box-shadow:inset 0 0 0 1px var(--line)}
.weapons{margin-top:12px}
"""

SCRIPT = """
const pick=k=>{document.querySelectorAll('button[data-k]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.k===k));
document.querySelectorAll('.mark,.pick').forEach(m=>m.classList.toggle('sel',m.dataset.k===k));
document.querySelectorAll('.n').forEach(n=>n.classList.toggle('hide',n.dataset.in.split(' ').includes(k)))};
document.querySelectorAll('button[data-k]').forEach(b=>['click','focus'].forEach(e=>b.addEventListener(e,()=>pick(b.dataset.k))));
document.querySelectorAll('.mark').forEach(m=>m.addEventListener('click',()=>pick(m.dataset.k)));pick('1');
"""
