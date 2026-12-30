# In-game load

Last checked: 2026-12-30

## What it measures

In-game load shows what a player has done so far in a game, beside what the same player has usually done by the same point.

It is written for ice hockey, where players rotate in shifts. The method also works for any sport with rolling substitutions.

It describes work done. It does not measure fatigue, and it does not say who should come off. The coach decides.

## Know what the evidence says

Tell the user these limits before you build a live screen:

- No study was found that shows live load data improves substitutions, performance, or results, in any sport.
- No published cut-off was found for shift length, time on ice, or work-to-rest ratio that marks a player as too tired. Do not invent one.
- No study was found that tests whether top speed falls from shift to shift as a hockey player tires.

The search was targeted, not a full systematic review, and was done on 2026-12-30.

Studies of whole games point in different directions:

- In one international game, 10 players made 46.7 ± 32.1 percent fewer sprints in period 3 than in period 1. Their rest on the bench was also 35.6 ± 34.0 percent longer (Brocherie et al., 2018).
- In 36 NHL players in one game, sprint skating speed was 5 to 8 percent higher in periods 1 and 2 than in period 3 and overtime (Lignell et al., 2018).
- In 20 men at 5 international matches, skating intensity fell in period 3. The authors could not say whether tactics or tiredness caused it (Douglas & Kennedy, 2020).
- In 122 player-games from one professional team, activity did not differ between periods, except that forwards had fewer hard decelerations per minute in period 2. The authors found no clear signs of fatigue (Rago et al., 2022).
- In the same study, more time on ice went with fewer accelerations and decelerations per minute, and a smaller share of time above 85 percent of maximal heart rate (r = −0.63 to −0.18). This is a correlation. Role, pacing, and tiredness can each cause it.
- In a skating test, a 3-minute rest between sets of sprints gave a higher average speed than a 2-minute rest, from set 2 onward (Baron et al., 2021). It was a test, not a game.

## Formula

Count only shifts that have ended by the chosen point in the game:

```text
shift_length    = shift end − shift start, in seconds of game time
ice_time        = Σ shift_length ÷ 60, in minutes
rest            = this shift's start − last shift's end, in seconds of real time, within one period
hi_per_minute   = high-intensity distance so far ÷ ice_time
pct_of_usual    = value so far ÷ usual value at the same point × 100
usual-variation band = usual ± t(n − 1) × SD × sqrt(1 + 1/n)
```

Define every term in the formula:

- Game time: the game clock, which stops when play stops
- Real time: the time of day, which keeps running
- High-intensity distance: distance above a skating speed threshold the user sets. Do not use a running threshold. See [ice-hockey.md](ice-hockey.md#use-speed-thresholds-built-for-skating).
- `usual value at the same point`: the mean of the player's earlier games, each cut at the same game time
- `n`: the number of earlier games with a value at that point
- `SD`: the sample standard deviation of those `n` values
- `t(n − 1)`: the two-sided 95 percent t value with `n − 1` degrees of freedom

The band is a prediction interval for one new value (NIST, Dataplot reference manual). Use it with at least 10 earlier games. It holds normal game-to-game change, so never call it measurement error.

### Choose game time or real time

Shift length depends on the clock. In one game, a shift lasted 85.7 ± 4.9 seconds with stoppages, and 44.0 ± 5.7 seconds without them (Brocherie et al., 2018). Pick one clock for shift length, name it, and keep it for every game.

Always measure rest in real time, because the player keeps recovering when the game clock stops. Leave out the intermissions, or show them separately.

## Calculate in-game load

Follow these steps to calculate the values:

1. Ask what the league allows on the bench during a game. Rules differ, and some players can refuse to wear a device.
2. Ask who will read the numbers during play, and what they may do with them. If nobody can act on a number, leave it off the screen.
3. Get one row for each shift, with the start and the end in game time and in real time.
4. Add the high-intensity distance and the top speed for each shift.
5. Choose the point in the game, such as the end of period 2.
6. Keep only shifts that ended by that point. Cut every earlier game at the same point.
7. Calculate the values so far for this game and for each earlier game.
8. Compare each value with the player's own usual at that point.
9. Show the value, the usual, the band, and `n` together.

Show these values, in this order:

| Value | How to read it |
|---|---|
| Time on ice so far | Direct fact, with no model |
| Mean shift length | Long shifts can come from the play, the score, or special teams |
| Median rest between shifts | Short rest often means a short bench or a special teams run |
| High-intensity distance so far | Rises with time on ice |
| High-intensity distance per minute of ice time | Separates harder skating from more skating |
| Top speed so far | A high value shows the player reached it. A low value alone shows little, because the play may not have asked for it |

Do not compare top speed on one shift with the shift before it. Use the highest value of the period or the game so far.

Use this Python code. `dressed` has one row for each player and game, with `athlete_id` and `game_date`. `shifts` has one row for each player and shift, with the columns `athlete_id`, `game_date`, `period`, `start_clock_s`, `end_clock_s`, `start_at`, `end_at`, `hi_distance_m`, and `top_speed_kmh`. The clock columns are seconds of game time since the start of the game, so period 2 starts at 1,200. The `_at` columns are real times with a time zone:

```python
import pandas as pd

def so_far(shifts, dressed, clock_s):
    """One row per athlete and game: totals from shifts that ended by clock_s of game time.

    dressed: one row for each athlete and game the athlete was in uniform for.
    """
    done = shifts[shifts["end_clock_s"] <= clock_s].sort_values("start_at").copy()
    done["ice_s"] = done["end_clock_s"] - done["start_clock_s"]
    by_period = done.groupby(["athlete_id", "game_date", "period"])
    done["rest_s"] = (done["start_at"] - by_period["end_at"].shift()).dt.total_seconds()
    out = done.groupby(["athlete_id", "game_date"]).agg(
        shifts=("ice_s", "size"), tracked=("top_speed_kmh", "count"),
        ice_min=("ice_s", lambda s: s.sum() / 60),
        mean_shift_s=("ice_s", "mean"), median_rest_s=("rest_s", "median"),
        hi_distance_m=("hi_distance_m", lambda v: v.sum(skipna=False)),
        top_speed_kmh=("top_speed_kmh", "max"))
    out = out.reindex(pd.MultiIndex.from_frame(dressed[["athlete_id", "game_date"]]))
    none_yet = out["shifts"].isna()
    out.loc[none_yet, ["shifts", "tracked", "ice_min", "hi_distance_m"]] = 0
    out["hi_m_per_min"] = out["hi_distance_m"] / out["ice_min"].where(out["ice_min"] > 0)
    return out.reset_index()
```

Then compare each player with their own usual. `roster` lists the players in this game, and 2,400 seconds is the end of period 2:

```python
from scipy import stats

NAMES = ["ice_min", "mean_shift_s", "median_rest_s", "hi_distance_m", "hi_m_per_min", "top_speed_kmh"]
table = so_far(shifts, dressed, 2400)
for athlete in roster:
    mine = table[table["athlete_id"] == athlete]            # never mix players
    now = mine[mine["game_date"] == today].iloc[0]
    before = mine[mine["game_date"] < today]
    print(athlete, int(now["shifts"]), "shifts,", int(now["tracked"]), "with tracking data")
    if now["shifts"] == 0:
        print("  No finished shift yet")
        continue
    for name in NAMES:
        old = before[name].dropna()
        n = len(old)
        if n < 10 or pd.isna(now[name]):
            print(" ", name, now[name], "no band,", n, "earlier games")
            continue
        half = stats.t.ppf(0.975, n - 1) * old.std(ddof=1) * (1 + 1 / n) ** 0.5
        print(" ", name, round(now[name], 1), "usual", round(old.mean(), 1),
              "band", round(old.mean() - half, 1), "to", round(old.mean() + half, 1))
```

A game with no finished shift by that point counts as 0 minutes. If you leave it out, the usual comes out too high.

Show the number of shifts with tracking data beside top speed. A shift with no data can hide the highest speed.

If one shift has no tracking data, the code gives no distance total for that game, because the total would be too low.

## Worked example

This player and all the numbers are made up. The player's 10 earlier games, cut at the end of period 2, are:

| Game | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Finished shifts | 16 | 14 | 14 | 14 | 16 | 14 | 14 | 14 | 16 | 14 |
| Time on ice (min) | 11.5 | 10.3 | 10.4 | 10.2 | 11.8 | 10.5 | 10.8 | 10.7 | 11.8 | 10.3 |
| Mean shift length (s) | 43.2 | 44.3 | 44.8 | 43.6 | 44.2 | 44.9 | 46.1 | 45.7 | 44.4 | 44.3 |
| Median rest (s) | 155 | 187 | 187 | 187 | 155 | 187 | 187 | 187 | 155 | 187 |
| High-intensity distance (m) | 1,018 | 976 | 906 | 857 | 989 | 922 | 916 | 922 | 1,188 | 1,001 |
| High-intensity distance per minute (m/min) | 88.3 | 94.5 | 86.7 | 84.3 | 83.9 | 87.9 | 85.1 | 86.4 | 100.4 | 96.9 |
| Top speed (km/h) | 31.4 | 30.5 | 31.7 | 31.0 | 30.8 | 31.1 | 30.2 | 31.4 | 30.3 | 32.0 |

In this game, the player had 18 finished shifts at the same point. The report shows this:

| Value | This game | Usual | Percent of usual | Usual-variation band | State |
|---|---|---|---|---|---|
| Time on ice (min) | 15.3 | 10.8 | 141.2 | 9.3 to 12.3 | Outside usual variation |
| Mean shift length (s, game time) | 51.0 | 44.6 | 114.5 | 42.5 to 46.7 | Outside usual variation |
| Median rest (s, real time) | 120.0 | 177.4 | 67.6 | 140.7 to 214.1 | Outside usual variation |
| High-intensity distance (m) | 1,212 | 969.5 | 125.0 | 752.1 to 1,186.9 | Outside usual variation |
| High-intensity distance per minute (m/min) | 79.2 | 89.4 | 88.6 | 75.8 to 103.1 | Within usual variation |
| Top speed (km/h) | 30.2 | 31.0 | 97.3 | 29.6 to 32.5 | Within usual variation |

Say this to the coach: "This player has 4.5 more minutes than usual at this point, with longer shifts and shorter rest. Distance per minute and top speed are within the usual range."

Do not say the player is tired, or that the player is fine.

The code used unrounded inputs, so a value you recalculate from the table can differ in the last digit.

## Do not show a freshness or energy score

Some tools show a live percent of energy left, often called freshness or battery. Some of these scores use a critical power model, with a balance called W' (say "W prime"). Ask the vendor which method theirs uses. This skill does not support the critical power calculation for hockey, for these reasons:

- The score is a model output, not a measurement. It depends on the recovery rate someone chose.
- No study was found that tests it in ice hockey or on skates.
- In 13 cyclists, five published recovery equations failed to predict when a rider was exhausted (Welburn et al., 2026). The authors recommend a recovery rate set for each person.
- Critical power needs long efforts. In 10 women on exercise bikes, tests of 68 to 193 seconds gave 201 ± 38 W. Tests of 193 to 485 seconds gave 164 ± 23 W (Bishop et al., 1998). A hockey shift lasts about 30 to 80 seconds (Vigh-Larsen & Mohr, 2024), so shifts are too short.
- No study was found that checks skating power from position data against a measured value in hockey.

If a vendor's tool shows this score, call it the vendor's model output. Ask the vendor for the formula, the recovery rate, and the test behind it. Show the facts above beside it.

## What changes the number

These choices change the result even when the player's work does not:

- The clock used for shift length, with or without stoppages.
- The speed threshold for high-intensity distance.
- The point in the game. A value at 30 minutes needs a usual at 30 minutes.
- Special teams. Power play and penalty kill time changes shifts, rest, and speed. Show it beside the values.
- Overtime, a short bench, or a penalty.
- A live feed that differs from the final file after the game. Compare live values only with live values, unless you have checked that they match.

## Units and typical range

These values come from the studies named. They are not targets:

| Population | Typical range | Source |
|---|---|---|
| Ice hockey players, review | Shifts of about 30 to 80 s, and about 15 to 25 min on ice per game | Vigh-Larsen & Mohr, 2024 |
| Elite male players, one international game | 7.4 ± 1.8 shifts per period, 44.0 ± 5.7 s each without stoppages | Brocherie et al., 2018 |

## Data you need

Collect this data:

- Source: the official shift report or a live shift feed, plus a tracking export with values for each shift.
- Clock: game time and real time for each shift. The official NHL shift report gives game time only, so rest in real time needs another source.
- Minimum data: at least 10 earlier games for each player before you show a band.

When the shift times and the tracking data come from different systems, match their clocks first. The `ams-data-setup` skill explains how, if it is installed.

## Common mistakes

These are the mistakes AI tools and spreadsheets make most often with in-game load:

- Comparing the end of period 2 with the player's usual full game.
- Counting a shift that is still going on. Its length and distance are not complete.
- Measuring rest on the game clock, which stops while the player rests.
- Counting an intermission as bench rest.
- Calling a player tired because one shift had a low top speed.
- Setting a red line for shift length or time on ice with no source.
- Showing a freshness score as if a sensor measured it.

## Example request

> At the second intermission I want one screen that shows each player's ice time, shift length, rest, and high-speed skating next to what they normally have by then.

## Check the result

Run these checks:

- Compare time on ice so far with the official report at the end of a period. Allow a second per period for rounding.
- Pick one player. Add up the shifts by hand.
- Confirm every earlier game is cut at the same game time.
- Confirm no rest value includes an intermission.
- Count the values outside the band. If nothing changed, expect about 5 percent by chance. With 20 players and 6 values, that is about 6 of 120.
- Confirm the screen has no word such as `tired`, `fresh`, or `ready`, and no advice to change a line.

## Sources

This file draws on these sources:

- Baron J, Gupta S, Bieniec A, Klich G, Gabrys T, Swinarew AS, Svatora K, Stanula A. Effect of rest period duration between sets of repeated sprint skating ability test on the skating ability of ice hockey players. Int J Environ Res Public Health. 2021;18(20):10591. https://doi.org/10.3390/ijerph182010591 Read in part, 2026-12-30: the conclusions.
- Bishop D, Jenkins DG, Howard A. The critical power function is dependent on the duration of the predictive exercise tests chosen. Int J Sports Med. 1998;19(2):125-129. https://doi.org/10.1055/s-2007-971894 Read in abstract form only, 2026-12-30.
- Brocherie F, Girard O, Millet GP. Updated analysis of changes in locomotor activities across periods in an international ice hockey game. Biol Sport. 2018;35(3):261-267. https://doi.org/10.5114/biolsport.2018.77826 Read in part, 2026-12-30: the results.
- Douglas AS, Kennedy CR. Tracking in-match movement demands using local positioning system in world-class men's ice hockey. J Strength Cond Res. 2020;34(3):639-646. https://doi.org/10.1519/JSC.0000000000003414 Read in abstract form only, 2026-12-30.
- Lignell E, Fransson D, Krustrup P, Mohr M. Analysis of high-intensity skating in top-class ice hockey match-play in relation to training status and muscle damage. J Strength Cond Res. 2018;32(5):1303-1310. https://doi.org/10.1519/JSC.0000000000001999 Read in abstract form only, 2026-12-30.
- NIST. Dataplot reference manual: prediction limits. https://itl.nist.gov/div898/software/dataplot/refman1/auxillar/predlimi.htm Source of the band for one new value.
- Rago V, Muschinsky A, Deylami K, Vigh-Larsen JF, Mohr M. Game demands of a professional ice hockey team with special emphasis on fatigue development and playing position. J Hum Kinet. 2022;84:195-205. https://doi.org/10.2478/hukin-2022-000078 Read in part, 2026-12-30: the abstract and the results.
- Vigh-Larsen JF, Mohr M. The physiology of ice hockey performance: an update. Scand J Med Sci Sports. 2024;34(1):e14284. https://doi.org/10.1111/sms.14284 Read in abstract form only, 2026-10-05.
- Welburn AJ, Pugh CF, Bailey SJ, Ferguson RA. W' reconstitution modelling during intermittent exercise performed to task failure. Eur J Appl Physiol. 2026;126(2):765-778. https://doi.org/10.1007/s00421-025-05912-0 Read in abstract form only, 2026-12-30.

The authors ran the Python code in this file on made-up data on 2026-12-30.
