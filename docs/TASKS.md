# Tasks

Build with Claude Opus 5.6 inside JetBrains Air or PyCharm.
- Start here: [LOOP_PROMPT.md](LOOP_PROMPT.md) runs one phase of building and critique
- What to build: [BUILD_PROMPT.md](BUILD_PROMPT.md)
- How it is checked: [CRITIC_PROMPT.md](CRITIC_PROMPT.md)

## Submit (Jan 9-11; deadline Jan 12, 2:00pm EST)
Text to paste: [SUBMISSION.md](SUBMISSION.md). What to say in the video: [VIDEO_SCRIPT.md](VIDEO_SCRIPT.md).

Only a person can do these:
- [ ] Open the Devpost submission form early and check every required field. The official rules have been read and checked
- [ ] Ask a VALORANT player or coach to read `src/c9hack/library/counters.toml` and the AI notes in `src/c9hack/library/notes.toml`
- [ ] Ask that person to check the place names on the maps too. Fix any in `src/c9hack/library/zone_names.toml`
- [ ] Take two PyCharm screenshots: a green **Tests** run, and the inspection results (Code > Inspect Code). Add them to
  `AI_SHOWCASE.md`, with anything else you did there yourself. Add the same to `SUBMISSION.md`
- [ ] Ask the organizers two things: may the app and its counts be shown in a public video, and does Riot's policy apply?
  Riot's VALORANT developer page lists "scouting" before a match as an unapproved use, but scouting is what Category 1 asks for
- [ ] In the same message, ask whether we may use the place names and points in `src/c9hack/library/places.toml`. They come from
  valorant-api.com, a community site, and the rules ask for the rights to third-party data. If not, a coach can place the points by hand
- [ ] Keep the written permission for Riot's minimaps and agent portraits. Check that it covers a public GitHub repo and a
  public video, not just use inside the app
- [ ] Record the video: under 3 minutes, public on YouTube, no unlicensed music
- [ ] Make the GitHub repo public, check that its About box shows the MIT license
- [ ] Follow the README on another computer
- [ ] Submit to Category 1, with the bonus link to `AI_SHOWCASE.md`

Done:
- [x] README steps tested on a clean copy of the repo
- [x] Description, methodology and what each tool did
