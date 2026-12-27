# AI showcase: how landfall was built, and which parts were a JetBrains tool

This is the bonus write-up for **Best AI-Powered Workflow Story**. It says what each AI tool did, where it was wrong,
and what we did not do. The rule for this file: if our run records do not show it, it is not here.

## The short, honest version

| Who or what | What it did in this repo | Is it a JetBrains tool? | Evidence |
|---|---|---|---|
| **Claude Code** (Anthropic), headless unattended sessions | Wrote almost everything: the GRID ingest, the throw model and its calibration, the setups and pre-plant analyses, the FastAPI app, the React UI, the docs, the assets, the tests around them | **No** | `git log` (119 commits at `a24f27f`), the phase notes below |
| **Junie CLI 26.11.4**, run headless in `build/` | Six bounded tasks, J1 to J6: a data guard, a held-out scorer with baselines, property tests, error-ellipse primitives, API tests, a judge-path dry run | **Yes** | Six commits, table below, and `README.md` section "JetBrains Tools" |
| **PyCharm, DataGrip, WebStorm, JetBrains Air**, used by a person | **Not done, not claimed.** No human session in any of them is recorded for this project, and this repo has no `.idea`, `.junie` or `.air` folder | Yes, but unused here | Nothing to point at, which is the point |

So the JetBrains share of this build is real but small: six Junie CLI tasks. The engine and the app are Claude Code's work.


One more limit up front: apart from Dependabot's updates, every commit in this history carries the same git author, whoever (or whatever) wrote the
change. Authorship by tool is therefore stated in commit messages (for example "written by Junie CLI, task J1") and in
the table below, not in the author field.

## What landfall is, in one paragraph

landfall is a VALORANT scouting app for coaches (Cloud9 x JetBrains "Sky's the Limit" 2026, Category 1). It names up to
3 spots players use an ability from, with round counts and a held-out check. Our own throw model, which was meant to
predict where utility lands, **failed its pre-registered gate**, so landfall draws where the player stood,
never where the utility lands or the device sits. The README has the numbers; this file is about the workflow that produced that outcome.

## How the work was organised

The build ran as a chain of phases, each one a fresh headless Claude Code session started by a small runner script.
A session read a runbook and a progress file, did one phase (day-0 data checks, ingest, throw model, setups, coach app,
assets, README, hardening, product polish, submission text), wrote its state back to the progress file, and ended.
The runbook scheduled Opus 5.5 for phases that needed judgment and Sonnet 5.5 for routine ones. Two kinds of review ran as
separate budget agents in every phase: a mechanical checker (commands with a yes/no answer) and a judgment reviewer
(checklists, design critique). A third, a fact-checker that compares every claim in judge-facing prose with files in the
repo, ran in the phases that produced such prose.
A phase ended when a QA round found nothing at medium severity or above, or at a round cap (usually 3).

Rules the agents were given, and which the history shows:

- **Protocol before code.** Pre-registered protocols were committed before the fit or run they govern (two exceptions, both disclosed: the setups league-card addendum came after the first run, `docs/SETUPS.md:212`, and the calibration fold fix re-ran the model, `docs/CALIBRATION.md:222`): the calibration protocol
  `99c0a03` (17:44) before the model code `cbfd437` (17:58); the setups protocol `b448aac`; the ellipse protocol
  `9ee8fe4` before its module `30b13dc`; the pre-plant protocol `3731e1b` (09:03) before its code `93ac61c` and its
  result `3992413`. This is why the failed gate could not be quietly reworded afterwards.
- **Aggregates only.** Agents were told to print only schema key names, counts, rates, sample sizes and fit metrics (at most a handful of anonymised rows for a schema question), never whole records or coordinates in bulk.
- **A guard in the repo.** `scripts/guard_no_data.py` (Junie task J1) blocks staged data, archives and fitted-parameter
  files (extended by Claude in `3ab7742` and `7ed202e`); the history was scanned with gitleaks at the end of each phase.
- **Human gates stayed human.** The agents never submitted, published, claimed an IDE session on a person's behalf or
  contacted any person. One example from the log: the first build phase waited on a human-only privacy check and the runner
  started it 30 times over about eight hours on 19 Dec with no new data work, until the human stopped the chain; the human
  cleared the check six days later. We did not measure what those sessions used. It is the clearest sign of where the
  autonomy stops.

## The six Junie CLI tasks

Each task was one prompt file with a precise target, run as
`junie "<task>"` from `build/` with `--share-anonymous-statistics=false` and a step cap (60 to 90). The prompts named no
data path (J1's prompt file was not kept and the log records it held none; J6's names the data folder only to forbid it) and the tasks ran on synthetic fixtures. We picked tasks that were bounded, testable and independent of the
engine's open questions, because we capped ourselves at six Junie tasks to stay within a shared monthly credit pool. Junie ran `pytest` and `ruff`
itself in tasks J1 to J5, and each result was committed unchanged unless the row says otherwise.

| # | Date | Commit | Task | Took | Where Junie was wrong, or what we had to correct |
|---|---|---|---|---|---|
| J1 | 19 Dec | `5521f65` | Data guard + 24 tests + CI step | 163 s | No defect in review. **Our prompt** missed archives and fitted-parameter file types, so Claude added them in `3ab7742` and `7ed202e`. First launch failed at auth: the CLI reads `JUNIE_API_KEY`, our env file named it `JUNIE_TOKEN`. |
| J2 | 25 Dec | `15ee02e` | Baselines and held-out scorer | about 10 min | A Junie subagent first wrote a **different API than the prompt asked**, plus helpers outside the task, and our first smoke run broke on it. Junie's final pass replaced it with the requested API. It also reported a real ruff failure in one of our files and correctly left it alone. |
| J3 | 25 Dec | `988c3b0` | 10 property-based tests for the setups step | about 11 min | Its one strict xfail was a real float-rounding defect (fixed in `7f1abf0`). It **missed a bigger bug** we had not asked about: a spot with one cast has spread 0 by definition, so 4,693 of 6,161 team-plan spots had casts from fewer than 3 rounds (`docs/SETUPS.md:103`; the first derived-store count was 4,481 spots with fewer than 3 casts) and most of them were labelled "lineups" for free. Claude found that by reading the run's aggregates and fixed it in `7f1abf0`. It never wrote the free-text final report the prompt asked for. The J3 commit (`988c3b0`) also carries a Claude-written `docs/SETUPS.md` addendum, so it is not purely Junie's. |
| J4 | 25 Dec | `30b13dc` | Error-ellipse module + 36 tests | about 4 min | **Junie was right and our prompt was wrong.** We asked for a test showing a Gaussian radius under-covers Student-t3 errors at 90%. Junie showed it over-covers (theoretical 0.9246) and pinned that instead (`test_student_t3_true_second_moment_gaussian_coverage_is_above_nominal`). It also flagged that shape and radius are estimated on the same residuals, which we then disclosed in `docs/ELLIPSE.md`. |
| J5 | 25 Dec | `2485b9a` | 15 API tests on a seeded synthetic store | about 3 min | Its brute-force oracle assigns casts to the nearest spot centre, which equals the engine's labelling only because the synthetic spots are far apart; overlapping spots are not exercised. It did not call this a gap. |
| J6 | 26 Dec | `11ee573` | Judge-path dry run with no data; tests; docs corrected | about 5 min | Found **real mismatches we had written**: `DEMO_MAX_SERIES` and `PORT` in `.env.example` were no-ops, a doc said "the scored abilities" where the code counts five, and `--record` crashed with a traceback when no clone was set (fixed by Claude in `1c83dc9`). It dropped the README test count instead of updating it, and it did not run the full suite (it said so). |

Junie's own usage reports were uneven (J1 reported $0.0934, J3 and J4 each a little over $0.10, J5 no cost field), and we
could not see the credit-pool effect from the CLI, so we state no total cost.

What this says about Junie, from six tasks and nothing more: it was fast on well-specified, testable work, it ran
pytest and ruff itself in J1 to J5, and it twice disagreed with us correctly (J4, J6). It was weakest where the task left
room, J2's subagent most of all. Its failures were visible because every task had a test or lint command to run.

## One PyCharm inspection, run by Claude Code

On 26 Dec Claude Code ran PyCharm 2026.3's code inspection from the command line (`inspect.sh`) on a copy of this repo, over `model/`.
Nobody worked in the IDE. It reported 24 problems. Claude fixed two: a database connection that `calibrate_ability` took and
never used, and a redundant pair of parentheses. It left the other 22:
spelling, style and naming notes, name shadowing, protected-member access, two short duplicated blocks, a stub-package suggestion, and
type and reference warnings. Counts: [`evidence/pycharm_inspection.json`](evidence/pycharm_inspection.json).

## Where the AI was wrong (and how it was caught)

The Junie rows above are one half. The other half is Claude Code's own mistakes, caught by Junie, the review agents or the chain's own checks:

1. **Docs promised settings the code never read** (`DEMO_MAX_SERIES`, `PORT`): caught by Junie J6, not by Claude.
2. **A headline contradicted its own test.** The self-scout tab led with "We give away these 3 spots" (true in-sample)
   while the leave-one-series-out check below it found no gap; the judgment reviewer caught it and the verdict became
   the headline, "No tell we can prove" (`0944dfe`).
3. **"One area" over pins that were far apart**, then a first fix that still said "the rest" about a distant spot:
   two review rounds, final fix `cca2e08`.
4. **A zero-width bootstrap read as proof.** A demo screen printed a zero-width interval and "from 0 to 0" because every series in
   the small demo subset happened to tie; the chain caught the "0 to 0" and the reviewer found the bracket, then a sibling branch that still claimed certainty (`cca2e08`,
   `ae39545`).
5. **A hard-coded sentence contradicted the data it sat beside** ("Gaussian ellipses miss", while most Gaussian ellipses held on the
   demo scope). The sentence is now generated from the marks and has a test.
6. **Derived data written outside its one allowed folder** by an early default; the chain caught it before a clean run
   and moved the folder.
7. **The fact-checker found wrong claims in our own prose, round after round.** From our run log: in the pre-plant
   phase 7 incorrect claims in round 1 and 6 in round 2; in the product-polish phase 8 wrong on-screen claims in round
   1; in the outside-review phase 9 incorrect claims of 32 checked; in the submission-text phase 7 incorrect of 50.
   Every one was fixed before the phase ended. The count did not fall to zero on its own, so the loop stayed in.

The largest correction was not a bug. The pre-registered throw model missed its gate (held-out median error 7.22 m for
shock bolt, measured against a damage-evidenced proxy, against 7.07 m for a constant-range guess), so the phase stopped and the human chose the pre-registered
degraded branch: origin spots only, no landing, no metres. Later phases built the parts that did not depend on that call while it was pending; afterwards the README, the app and the submission text were rewritten to match, and the Calibration page shows the miss. The first demo video (26 Dec) was cut from the synthetic fixture; the current one (27 Dec) was recorded on the live demo, which shows results derived from the licensed data and holds no GRID file.

## The data claim, worded exactly

No GRID data file was ever committed here or uploaded. The [live demo](https://landfall.edycu.dev/) shows results derived from it; its files, with one mark per cast, are on that site and not in this repo. We read Cloud9's Discord answers on heatmaps, match summaries and not re-uploading the files as allowing that. **Claude Code agents wrote and
ran code that read the data; what they printed into their sessions was limited to aggregates** (counts, rates, sample
sizes, fit metrics). Since the live demo was built on 27 Dec, sessions have also displayed what it publishes (spots, map cells, plotted cast marks). That limit was a rule we set, not something a tool enforces; the repo is scanned for data files, but we did not audit the Claude Code session transcripts. The Junie tasks
ran on synthetic fixtures and read no GRID file. Outside model reviewers were sent code, README or spec text, with the GRID figures withheld by a bundle script. One reviewer's file tools also read the unscrubbed README, screenshots of the app on real data and private working files; none of the raw or derived data files were reached. Data sharing was on in that reviewer's tool when we checked later that day. We then switched on its no-training mode and blocked its access to our files. We have logged that for the licence check rather than hide it.

On 26 Dec 2026 we rewrote this repo's history once, to remove tables of figures derived from the licensed data from three evidence files in six early commits. Commit dates, order and messages were kept; commit IDs changed, so older versions of these docs quote IDs that no longer exist.

## What we did not do

- No human PyCharm, DataGrip, WebStorm or Air session is recorded (see the first table).
- Junie did not write the throw model, the setups engine or the app (it wrote the baselines, held-out scorer and ellipse primitives that the calibration, ellipse and setups scripts call, including the fold assignment and bootstrap behind the 18.1% figure; the app does not call Junie's code, it recomputes plans from the derived store through `model/setups.py` and `model/selfscout.py` and reads the saved calibration and pre-plant evidence), and it was not used interactively in an IDE or in Air.
- The AI-assisted claims here come from our run log and git history. The run log is a private working file, not part of
  this repo, so figures that come only from it (the review-round counts) are ours to state, not yours to re-check.

## Reproduce what is checkable

```bash
git show --stat 5521f65 15ee02e 988c3b0 30b13dc 2485b9a 11ee573   # the six Junie commits, J1 to J6
git show 99c0a03 --stat && git show cbfd437 --stat   # protocol first, code second
make test                                            # 291 Python tests
cd web && npx vitest run                             # 60 UI tests
make demo-synthetic                                  # the app with no GRID file, labelled synthetic
```

## What we would tell another team

1. Give the second tool a bounded task with a command that proves it (tests, lint, a dry run). Every useful Junie
   result here was one a test could confirm or refute.
2. Write the protocol and commit it before the code runs. It made a failed result impossible to soften.
3. Treat gaps in your own prompt as yours (J1, J3, J4). Three of the six rows (J1, J3, J4) trace to gaps or errors in our prompts.
4. Budget a fact-checker against your own prose. Our agents wrote confident sentences the data did not support, in
   round after round.
