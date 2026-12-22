"""File work for the prompt-engineer skill: job files, blind packets and vote counting.

Method from gpt-prompt-engineer by Matt Shumer (MIT): blind pairs, judged in both orders.
Models never see candidate names and never count votes; this script does both jobs.
"""

import argparse
import itertools
import json
import random
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path("derived/prompt-engineer")
LETTERS = "ABCDEFGH"


def load(run: Path) -> tuple[list[dict], dict[str, str]]:
    cases = json.loads((run / "cases.json").read_text())
    prompts = {p.stem: p.read_text() for p in sorted((run / "candidates").glob("*.md"))}
    if not 2 <= len(prompts) <= len(LETTERS):
        sys.exit(f"Need 2-{len(LETTERS)} candidates, found {len(prompts)}")
    ids = [c["id"] for c in cases]
    if not ids or len(set(ids)) != len(ids):
        sys.exit("Cases need unique ids, and at least one case")
    return cases, prompts


def fill(prompt: str, variables: dict[str, str]) -> str:
    """Put each variable into its {{NAME}} slot. A missing slot is an error, not a guess."""
    missing = [name for name in variables if f"{{{{{name}}}}}" not in prompt]
    if missing:
        raise ValueError(f"no slot for {', '.join(missing)}")
    parts = [prompt]
    for name, value in variables.items():
        slot = f"{{{{{name}}}}}"
        # Split only the prompt's own text, so a value containing {{X}} is left alone.
        parts = [
            piece
            for i, part in enumerate(parts)
            for piece in (_split(part, slot, value) if i % 2 == 0 else [part])
        ]
    return "".join(parts)


def _split(text: str, slot: str, value: str) -> list[str]:
    out: list[str] = []
    for i, piece in enumerate(text.split(slot)):
        out += [value, piece] if i else [piece]
    return out


def inputs(run: Path) -> None:
    cases, prompts = load(run)
    (run / "runs").mkdir(exist_ok=True)
    for name, prompt in prompts.items():
        for case in cases:
            try:
                text = fill(prompt, case["variables"])
            except ValueError as error:
                sys.exit(f"{name}.md: {error}")
            job = run / "runs" / f"{name}--{case['id']}.in.md"
            job.write_text(text)
            print(f"{job} -> {str(job).replace('.in.md', '.out.md')}")


def packets(run: Path, seed: int | None = None) -> None:
    cases, prompts = load(run)
    (run / "judge").mkdir(exist_ok=True)
    rng, key, task = random.Random(seed), {}, (run / "task.md").read_text()
    for case in cases:
        order = list(prompts)
        rng.shuffle(order)
        for n, names in enumerate((order, order[::-1]), 1):
            labels = dict(zip(LETTERS, names))
            body = [f"# Task\n{task}", f"# Input\n{json.dumps(case['variables'], indent=2)}"]
            for letter, name in labels.items():
                answer = (run / "runs" / f"{name}--{case['id']}.out.md").read_text()
                body.append(f"# Answer {letter}\n<answer>\n{answer}\n</answer>")
            (run / "judge" / f"{case['id']}-{n}.md").write_text("\n\n".join(body))
            key[f"{case['id']}-{n}"] = labels
            print(run / "judge" / f"{case['id']}-{n}.md")
    (run / "key.json").write_text(json.dumps(key, indent=2))


def read_votes(labels: dict[str, str], verdict: dict) -> dict[tuple[str, str], str]:
    """Return {(candidate, candidate): winner or 'tie'}, refusing incomplete verdicts."""
    votes = {}
    for row in verdict["pairs"]:
        a, b, winner = row["x"], row["y"], row["winner"]
        if a not in labels or b not in labels or a == b or winner not in (a, b, "tie"):
            raise ValueError(f"bad row {row}")
        pair = tuple(sorted((labels[a], labels[b])))
        if pair in votes:
            raise ValueError(f"pair {a}{b} judged twice")
        votes[pair] = "tie" if winner == "tie" else labels[winner]
    expected = set(itertools.combinations(sorted(labels.values()), 2))
    if set(votes) != expected:
        raise ValueError(f"{len(votes)} of {len(expected)} pairs judged")
    return votes


def combine(first: str, second: str) -> str:
    """A win counts only if the judge picked it in both orders, or picked it once and tied once."""
    picks = {first, second} - {"tie"}
    return picks.pop() if len(picks) == 1 else "tie"


def tally(key: dict, verdicts: dict[str, dict]) -> tuple[dict, int, int]:
    """Return head-to-head wins {(winner, loser): cases}, order flips, and comparisons."""
    wins: dict[tuple[str, str], int] = defaultdict(int)
    flips = total = 0
    for case in sorted({name.rsplit("-", 1)[0] for name in key}):
        one, two = (
            read_votes(key[f"{case}-{n}"], verdicts[f"{case}-{n}"]) for n in (1, 2)
        )
        for pair in one:
            total += 1
            flips += len({one[pair], two[pair]} - {"tie"}) == 2
            winner = combine(one[pair], two[pair])
            if winner != "tie":
                wins[winner, pair[0] if winner == pair[1] else pair[1]] += 1
    return dict(wins), flips, total


def pick(names: list[str], wins: dict, failed: dict[str, int], length: dict[str, int]) -> tuple[str, str]:
    """Fewest failed checks first. Votes only choose between prompts that are equally correct."""
    best = min(failed.values())
    pool = [n for n in names if failed[n] == best]
    if len(pool) == 1:
        return pool[0], "it failed the fewest checks"
    beats = lambda a, b: wins.get((a, b), 0) > wins.get((b, a), 0)
    for name in pool:
        if all(beats(name, other) for other in pool if other != name):
            return name, "it beat every other prompt that did as well on the checks"
    unbeaten = [n for n in pool if not any(beats(o, n) for o in pool if o != n)] or pool
    if "current" in unbeaten:
        return "current", "no clear winner, so keep the prompt you have"
    return min(unbeaten, key=lambda n: length[n]), "no clear winner, so take the shortest"


def score(run: Path) -> None:
    cases, prompts = load(run)
    key = json.loads((run / "key.json").read_text())
    verdicts, failed, checked = {}, dict.fromkeys(prompts, 0), dict.fromkeys(prompts, 0)
    for name in key:
        verdicts[name] = json.loads((run / "judge" / f"{name}.json").read_text())
        try:
            read_votes(key[name], verdicts[name])
        except (ValueError, KeyError) as error:
            sys.exit(f"judge/{name}.json: {error}. Run that judge again.")
    for name, case in itertools.product(prompts, cases):
        want = case.get("checks", [])
        if not want:
            continue
        got = json.loads((run / "checks" / f"{name}--{case['id']}.json").read_text())
        if len(got) != len(want) or any(type(row["pass"]) is not bool for row in got):
            sys.exit(f"checks/{name}--{case['id']}.json: need {len(want)} true/false results")
        checked[name] += len(got)
        failed[name] += sum(not row["pass"] for row in got)
    wins, flips, total = tally(key, verdicts)
    winner, why = pick(list(prompts), wins, failed, {n: len(p) for n, p in prompts.items()})
    lines = ["| Prompt | Checks passed | Comparisons won | Lost |", "|---|---|---|---|"]
    for name in prompts:
        won = sum(v for (a, _), v in wins.items() if a == name)
        lost = sum(v for (_, b), v in wins.items() if b == name)
        lines.append(f"| {name} | {checked[name] - failed[name]}/{checked[name]} | {won} | {lost} |")
    lines += [
        "",
        f"Winner: **{winner}**, because {why}.",
        f"Judges changed their pick when the order was swapped in {flips} of {total} comparisons.",
        f"Based on {len(cases)} test cases, so treat small gaps as noise.",
    ]
    (run / "report.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("step", choices=["init", "inputs", "packets", "score"])
    parser.add_argument("run", help="short name for this run, such as critic-v2")
    args = parser.parse_args()
    if Path(args.run).name != args.run or args.run in (".", ".."):
        sys.exit("Use a plain name, not a path")
    run = ROOT / args.run
    if args.step == "init":
        if run.exists():
            sys.exit(f"{run} already exists; choose another name")
        for folder in ("candidates", "runs", "judge", "checks"):
            (run / folder).mkdir(parents=True)
        print(run)
    else:
        {"inputs": inputs, "packets": packets, "score": score}[args.step](run)


if __name__ == "__main__":
    main()
