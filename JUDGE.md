# For judges: landfall in 30 seconds

**Where VALORANT players stand to set up and throw utility, with the sample size and a held-out check.**

## Click path (nothing to install)

1. Open the **[live demo](https://edycutjong.github.io/landfall/)**. It opens on Cypher trapwires, Haven attack: 3 spots, each with
   its round count, and 65.5% of 4,784 held-out rounds had a setup from spots picked without their series.
   That is the scope with the most rounds, not a typical one: all trapwire scopes pooled give 45.0%.
2. Press **Watch every cast in order**. Every cast appears on the plant clock and the red rings close on the usual spots.
3. Change **Ability** (Killjoy alarmbot, Vyse shear, Chamber trademark, ...), **Map** or **Side**: the plan and its held-out check change. Change **Opponent**: the spots stay the league's, and
   the card counts that opponent's rounds from them.
4. Open **Calibration**. This is the throw model we tried and turned off. It missed its own bar, so no landing is drawn.

The demo shows results derived from the hackathon's GRID data, all 856 series, opponents anonymised; there is no GRID file in it. An
[invented-data version](https://edycutjong.github.io/landfall/synthetic/) is one click away. The **[video](https://youtu.be/PBdVQRjD-vA)**
(2:36) was recorded on invented data, before placeables were added.

## On your own GRID clone (real data)

```bash
git clone https://github.com/edycutjong/landfall && cd landfall
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo
```

76.0 s from start to served on one run with a warm cache and 62 series ([`docs/DEMO.md`](docs/DEMO.md)).

## What we measured on GRID data

| Claim | Number | Where |
|---|---|---|
| Usual trapwire spots before the plant, re-picked without the tested series, still caught | 45.0% of 21,113 team-rounds, 521 series (trademark 39.4%, alarmbot 37.8%, shear 37.1%) | [`docs/SETUPS.md`](docs/SETUPS.md) |
| Post-plant shock-bolt spots, re-picked without the tested series, still caught | 18.1% of 3,297 team-rounds, 569 series (24.4% on the series they were picked from) | [`docs/SETUPS.md`](docs/SETUPS.md) |
| Setup abilities that held up as a team habit before the plant | 1 of 14 (Viper's toxic screen) | [`docs/PREPLANT.md`](docs/PREPLANT.md) |
| Our throw model against a constant-range guess, shock bolt | 7.22 m vs 7.07 m median miss: it failed, so no landing is drawn | [`docs/CALIBRATION.md`](docs/CALIBRATION.md) |

## Honest limits

- landfall shows where the player **stood**. It cannot show where a throw lands or where a device sits.
- For the four placeables no team habit passed our check, so their cards show the league's usual spots.
- After the plant, for shock bolt and snake bite, a team's own spots were not measurably better than the league's usual ones, and the card says so.
- The plan's spots caught 18.1% of held-out post-plant shock-bolt team-rounds, so most throws come from somewhere else.

## JetBrains tools

Six Junie CLI tasks, each a commit, with what we had to correct or note: [README](README.md#-jetbrains-tools-what-each-tool-did) and
[AI_SHOWCASE.md](AI_SHOWCASE.md).
