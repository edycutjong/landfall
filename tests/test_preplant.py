"""Pre-plant setup-utility stability check (docs/PREPLANT.md): split, scope rule, date-ordered evaluation."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from pathlib import Path

import numpy as np
import pytest

from model import setups as S
from scripts import preplant as P
from scripts import setups as run
from tests.test_setups import _synthetic_scope

DOC = Path(__file__).resolve().parents[1] / "docs" / "PREPLANT.md"


def _names(line: str) -> list[str]:
    return re.findall(r"`([a-z'-]+)`", line)


def test_scope_abilities_match_the_protocol():
    text = DOC.read_text()
    in_par = text.split("**In scope (14):**")[1].split("\n\n")[0]
    assert tuple(_names(in_par)) == P.SCOPE_ABILITIES
    out_block = text.split("**Out (65)")[1].split("`rendezvous` (a teleport anchor)")[0]
    out = _names(out_block)
    assert len(out) == 65 and len(set(out)) == 65
    assert not set(out) & set(P.SCOPE_ABILITIES)


def test_bonferroni_level_is_the_protocol_level():
    assert P.BONF_LEVEL == pytest.approx(1 - 0.05 / 14)


def test_parse_date_accepts_z_and_offset():
    assert P.parse_date("2025-03-01T18:00:00Z") == P.parse_date("2025-03-01T19:00:00+01:00")
    with pytest.raises(ValueError):
        P.parse_date("")


def test_date_split_cut_and_ties_go_to_train():
    base = datetime(2025, 1, 1)
    dates = {i: base + timedelta(days=i) for i in range(10)}
    dates[10] = dates[6]  # a tie with the cut series
    cut, fold = P.date_split(dates, 0.70)
    assert cut == dates[6]  # 11 series, ceil(7.7) = 8th by (date, row): rows 0..5, 6, 10 -> row 10 sits at the cut date
    assert all(fold[s] == 0 for s in dates if dates[s] <= cut)
    assert all(fold[s] == 1 for s in dates if dates[s] > cut)
    assert fold[10] == 0 and fold[6] == 0
    with pytest.raises(ValueError):
        P.date_split({}, 0.7)


def _date_folds(d, q=0.7):
    series = sorted({int(s) for s in d["series_row"]})
    # series_row = team * 100 + s: date by s, so every team has earlier and later series
    dates = {s: datetime(2025, 1, 1) + timedelta(days=s % 100, minutes=s // 100) for s in series}
    _, fold = P.date_split(dates, q)
    return np.array([fold[int(s)] for s in d["series_row"]]), fold


def test_test_folds_learns_only_from_earlier_series(monkeypatch):
    d, _ = _synthetic_scope(habit=True)
    folds, _ = _date_folds(d)
    seen = []
    real = S.find_spots

    def spy(xy, rounds, **kw):
        seen.append(len(xy))
        return real(xy, rounds, **kw)

    monkeypatch.setattr(S, "find_spots", spy)
    rows = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1, test_folds=(1,))
    assert seen == [int((folds == 0).sum())]
    later = {int(s) for s, f in zip(d["series_row"], folds, strict=True) if f == 1}
    assert rows and {r[0] for r in rows} <= later


def test_default_test_folds_unchanged():
    d, folds = _synthetic_scope(habit=True)
    a = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1)
    b = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1,
                           test_folds=tuple(range(run.N_FOLDS)))
    assert a == b


@pytest.mark.parametrize(("habit", "expected"), [(True, True), (False, False)])
def test_date_split_detects_a_habit_only_when_there_is_one(habit, expected):
    d, _ = _synthetic_scope(habit=habit, n_series=12)
    folds, _ = _date_folds(d)
    rows = run.evaluate_scope(d, np.arange(len(d["ox"])), folds, r_cm=250.0, target=0.8, seed=1, test_folds=(1,))
    assert run.summarise(rows, 6, 500)["supported"] is expected


def test_bootstrap_level_widens_and_default_is_95():
    rng = np.random.default_rng(3)
    ser = np.repeat(np.arange(40), 5)
    cols = np.column_stack((rng.random(200) < 0.5, rng.random(200) < 0.4)).astype(float)
    a = run.series_bootstrap(cols, ser, n_boot=400, diffs=((0, 1),))
    b = run.series_bootstrap(cols, ser, n_boot=400, diffs=((0, 1),), level=0.95)
    c = run.series_bootstrap(cols, ser, n_boot=400, diffs=((0, 1),), level=P.BONF_LEVEL)
    assert a == b
    assert c["diff"][0]["lo"] <= a["diff"][0]["lo"] and c["diff"][0]["hi"] >= a["diff"][0]["hi"]


def test_evaluate_drops_undated_series_and_keys_by_scope():
    d, _ = _synthetic_scope(habit=True)
    d["ability"] = np.array(["turret"] * len(d["ox"]), dtype=object)
    folds, _ = _date_folds(d)
    folds = folds.copy()
    undated = int(d["series_row"][0])
    folds[d["series_row"] == undated] = -1
    scopes = {("turret", "pre", "m1", "defender"): np.arange(len(d["ox"]))}
    by_ab, n = P.evaluate(d, scopes, folds)
    assert by_ab["turret"] and all(r[0] != undated for r in by_ab["turret"])
    assert all(r[1].startswith("('turret', 'pre', 'm1', 'defender')|") for r in by_ab["turret"])
    assert n["turret"] >= 1 and all(not by_ab[a] for a in P.SCOPE_ABILITIES if a != "turret")
