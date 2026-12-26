# For judges: landfall in 30 seconds

**Which VALORANT utility spots to clear first, with the sample size and a held-out check.**

## Click path (nothing to install)

1. Open the **[live demo](https://edycutjong.github.io/landfall/)**. It opens on a finished plan: up to 3 spots to clear, each with its round count.
2. Press **Watch every cast in order**. Every throw appears on the plant clock and the red rings close on the usual spots.
3. Change **Map** or **Thrown by**: the plan and its held-out check change. Change **Opponent**: the spots stay the league's, and
   the card counts that opponent's rounds from them.
4. Open **Calibration**. This is the throw model we tried and turned off. The misses shown here are invented too; the GRID
   result is in the table below.

Everything in the live demo is invented and says so on every screen: GRID data is licensed to each participant and may not
be hosted. The **[video](https://youtu.be/PBdVQRjD-vA)** (2:36) walks through the app.

## On your own GRID clone (real data)

```bash
git clone https://github.com/edycutjong/landfall && cd landfall
STL_DATA_DIR=/path/to/your/stl-hackathon-2026-grid-starter make demo
```

143.2 s from start to served on one run with a warm cache and 62 series ([`docs/DEMO.md`](docs/DEMO.md)).

## What we measured on GRID data

| Claim | Number | Where |
|---|---|---|
| Post-plant shock-bolt spots, re-picked without the tested series, still caught | 18.1% of 3,297 team-rounds, 569 series (24.4% on the series they were picked from) | [`docs/SETUPS.md`](docs/SETUPS.md) |
| Setup abilities that held up as a team habit before the plant | 1 of 14 (Viper's toxic screen) | [`docs/PREPLANT.md`](docs/PREPLANT.md) |
| Our throw model against a constant-range guess, shock bolt | 7.22 m vs 7.07 m median miss: it failed, so no landing is drawn | [`docs/CALIBRATION.md`](docs/CALIBRATION.md) |

## Honest limits

- landfall shows where utility is **thrown from**. It cannot show where it lands.
- After the plant, for shock bolt and snake bite, a team's own spots were not measurably better than the league's usual ones, and the card says so.
- The plan's spots caught 18.1% of held-out post-plant shock-bolt team-rounds, so most throws come from somewhere else.

## JetBrains tools

Six Junie CLI tasks, each a commit, with what we had to correct or note: [README](README.md#-jetbrains-tools-what-each-tool-did) and
[AI_SHOWCASE.md](AI_SHOWCASE.md).
