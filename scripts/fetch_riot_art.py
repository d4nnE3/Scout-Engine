# /// script
# requires-python = ">=3.14"
# dependencies = ["pillow"]
# ///
"""Download the minimaps and agent portraits the app does not have yet. Only needed when a map or an agent is added.

    uv run scripts/fetch_riot_art.py

Each minimap comes with the numbers that place it on game coordinates, so it is lined up by arithmetic, not by eye.
"""

import json
import re
from io import BytesIO
from pathlib import Path
from urllib.request import Request, urlopen

from PIL import Image

APP = Path(__file__).parents[1] / "src" / "c9hack"
SOURCE = "https://valorant-api.com/v1/"
PICTURE = re.compile(r"https://media\.valorant-api\.com/[a-z0-9/-]+\.png")


def get(url: str) -> bytes:
    with urlopen(Request(url, headers={"User-Agent": "map-image-fetcher"}), timeout=60) as answer:
        return answer.read()


def picture(url: str, size: int) -> Image.Image:
    if not PICTURE.fullmatch(url):
        raise ValueError(f"unexpected picture address: {url}")
    return Image.open(BytesIO(get(url)), formats=["PNG"]).convert("RGBA").resize((size, size), Image.Resampling.LANCZOS)


def main() -> None:
    maps, agents = APP / "static" / "riot" / "maps", APP / "static" / "riot" / "agents"
    maps.mkdir(parents=True, exist_ok=True)
    agents.mkdir(parents=True, exist_ok=True)
    wanted = {name for name in re.findall(r"^(\w+) = \[", (APP / "library" / "places.toml").read_text("utf-8"), re.M)}
    lines = ["# Where Riot's minimap pictures sit, in game units. Written by scripts/fetch_riot_art.py; do not edit.",
             "# The picture's left edge is at y = left, its top edge at x = top, and it covers width by height."]
    for found in sorted(json.loads(get(SOURCE + "maps"))["data"], key=lambda m: m["displayName"]):
        name = found["displayName"].lower()
        if name in wanted:
            across, down = found["xMultiplier"], -found["yMultiplier"]
            if not (maps / f"{name}.png").is_file():
                picture(found["displayIcon"], 1024).save(maps / f"{name}.png", optimize=True)
            lines.append(f"{name} = {{ left = {-found['xScalarToAdd'] / across:.0f}, top = {found['yScalarToAdd'] / down:.0f}, "
                         f"width = {1 / across:.0f}, height = {1 / down:.0f} }}")
    (APP / "library" / "map_images.toml").write_text("\n".join(lines) + "\n", encoding="utf-8")
    for found in json.loads(get(SOURCE + "agents?isPlayableCharacter=true"))["data"]:
        file = agents / f"{re.sub('[^a-z]', '', found['displayName'].lower())}.png"
        if not file.is_file():
            picture(found["displayIcon"], 160).save(file, optimize=True)


if __name__ == "__main__":
    main()
