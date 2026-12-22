"""Which abilities count as utility, and what each is for. Reviewed by hand; edit it here only.

The groups are in the order coaches asked for. Anything not listed is left out of tells on purpose:
ultimates, movement (such as Rendezvous or Tailwind), healing and buffs, weapons (Headhunter), Astra's
stars (they do nothing until used), and Miks's M-Pulse (one event for two different uses).
"""

GROUPS: dict[str, tuple[str, ...]] = {
    "placeable": (
        "trapwire", "spycam", "cyber-cage",  # Cypher
        "alarmbot", "turret", "nanoswarm",  # Killjoy
        "shear", "razorvine",  # Vyse
        "trademark",  # Chamber
        "sonic-sensor", "barrier-mesh",  # Deadlock
        "chokehold", "interceptor",  # Veto
    ),
    "recon": (
        "recon-bolt", "owl-drone", "haunt", "prowler", "trailblazer", "stealth-drone", "zero-point", "boom-bot",
        "wingman",
    ),
    "smoke": (
        "dark-cover", "sky-smoke", "toxic-screen", "poison-cloud", "nebula-dissipate", "ruse", "waveform",
        "cloudburst", "cove", "high-tide", "blaze", "fast-lane",
    ),
    "stall": (
        "incendiary", "snake-bite", "hot-hands", "mosh-pit", "paint-shells", "frag-ment", "aftershock",
        "fault-line", "relay-bolt", "shock-bolt", "slow-orb", "barrier-orb", "seize", "gravnet", "nova-pulse",
        "gravity-well", "storm-surge", "guided-salvo", "special-delivery", "saturate", "undercut", "meddle",
    ),
    "flash": (
        "flashpoint", "paranoia", "curveball", "guiding-light", "flash-drive", "blindside", "leer", "dizzy",
        "arc-rose",
    ),
}
GROUP_OF = {ability: group for group, abilities in GROUPS.items() for ability in abilities}
