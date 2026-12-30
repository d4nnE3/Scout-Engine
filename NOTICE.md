# What the MIT license does not cover

The [MIT license](LICENSE) applies only to the original code and writing of the SCOUT ENGINE contributors. We hold no rights in the things below and grant none.

| What | Where | Terms |
|---|---|---|
| Match data | Not in this repository | © GRID eSports GmbH and Riot Games, Inc. (event files), © 2026 Cloud9 Esports, Inc. (everything else). Get it from the [starter repo](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter), under its own [data license](https://github.com/cloud9esports/stl-hackathon-2026-grid-starter/blob/main/LICENSE.md). Only registered participants may use it, and only during the hackathon |
| Results made from the data | `docs/images/`, and the counts, scores and match numbers in `README.md`, `AI_SHOWCASE.md`, `AGENTS.md`, `docs/`, `tests/`, `scripts/` and code comments | Not covered by MIT. Provided for hackathon demonstration only, under Section 4(b) of the data license |
| One test result kept in code | `BUYS_BY_VOTE` in `src/c9hack/analysis/board_test.py` says which buy-level rates may be shown. It holds no counts or rates | Same as above. `scripts/check_buys.py` works it out again from your own copy |
| Minimaps and agent portraits | `src/c9hack/static/riot/` | Belong to Riot Games |
| Place names and points | `src/c9hack/library/places.toml` | From valorant-api.com, a community site. The names are Riot Games' |
| Barlow fonts | `src/c9hack/static/fonts/` | SIL Open Font License, in `LICENSE.txt` beside them |

Everything the app shows is worked out on your computer, from your own copy of the data. `derived/`, where it keeps the results, is never committed.
