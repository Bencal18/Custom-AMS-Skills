# Game report

Last checked: 2026-12-30

## What it covers

This file shows how to build a one-page game report for a coach. Each row is one player. Each value sits beside the same player's own usual game.

The report has three versions:

- **After a period:** compares this period with the player's earlier games for the same period.
- **After a game:** compares this game with the player's earlier games.
- **Last 4 weeks:** shows four 7-day totals for each player.

The report describes what each player did. It does not say why, and it does not say who should play or rest. The coach decides.

The layout and the rules are design guidance from practice. No study was found that tests whether this report changes decisions or results.

In a survey of 176 coaches, players, and performance staff in professional English soccer, the training data coaches most often wanted was high-intensity actions and work rate. Too much information was one of the main barriers to useful feedback (Nosek et al., 2021). So keep the page to a few columns.

## Formula

Compare each value with the player's own earlier games:

```text
usual            = mean of the player's earlier games this season, for the same measure and the same period
pct_of_usual     = value ÷ usual × 100
usual-variation band = usual ± t(n − 1) × SD × sqrt(1 + 1/n)
per_minute       = high-intensity distance ÷ minutes played
```

Define every term in the formula:

- `value`: the player's value for this game or this period
- Earlier games: games before this one, in which the player played. Never include this game in its own usual.
- `n`: the number of earlier games with a value
- `SD`: the sample standard deviation of those `n` values, dividing by `n − 1`
- `t(n − 1)`: the two-sided 95 percent t value with `n − 1` degrees of freedom, `T.INV.2T(0.05, n - 1)` in a spreadsheet

The band is the one in [flagging-change.md](flagging-change.md#use-usual-variation-when-no-te-exists). Use it with at least 10 earlier games. It holds real game-to-game change as well as measurement error, so never call it measurement error.

## Build the report

Follow these steps in order:

1. Ask the coach which decision the report supports, and when they read it.
2. Ask for the period or game, the season start date, and the roster for the game.
3. Pick no more than five measures. Offer minutes played, high-intensity distance, high-intensity distance per minute, top speed, and one load measure.
4. Take minutes from the official game report when there is one. For ice hockey, minutes are time on ice.
5. Ask for the speed threshold behind the high-intensity distance. Confirm it is the same in every game.
6. Check that the device, the software settings, and the units match across the games. If they changed, start a new usual from that date.
7. Calculate the usual, the percent, and the band for each player and measure.
8. Give each value one state from the table below.
9. Sort by position group, then by player. Do not rank the players, and do not add the columns into one score.
10. Put the game, the date, the period, and the number of players with data at the top.
11. Fit the page on one landscape sheet, and print a test copy.

Use these states:

| State | Rule |
|---|---|
| Within usual variation | At least 10 earlier games, and the value is inside the band |
| Outside usual variation | At least 10 earlier games, and the value is outside the band |
| Fewer than 10 earlier games | Show the value, the usual, and `n`, with no band |
| No data | The player played, but the value is missing, or the minutes are missing. Give the reason if you know it |
| Did not play | The minutes are 0. Never show the measures as 0 |
| Not in the file | The player is on the roster, but has no row. Ask why |

### Compare a period with the same period

Compare period 1 with the player's usual period 1. A full game holds more minutes than one period, so a full-game usual makes every period look low.

For example, take a made-up player whose usual period 1 is 520 m, and whose usual full game is 1,560 m. A period 1 of 560 m is 107.7 percent of the usual period 1. It is only 35.9 percent of the usual full game.

### Read volume beside minutes

Total distance and high-intensity distance grow with minutes played. Always show minutes, and show the per-minute value beside the total. A high total with a usual per-minute value means the player played more, not harder.

Read top speed with care. A game or a period may not have asked the player for top speed. A high value shows the player reached it. A low value alone shows little.

Expect wide swings. In professional soccer, the match-to-match coefficient of variation, which is the SD as a percent of the mean, was 16.2 ± 6.4 percent for high-speed running and 30.8 ± 11.2 percent for sprint distance (Gregson et al., 2010). These are soccer values. Do not use them as a band for another sport or player.

### Build the 4-week version

A calendar month has 28 to 31 days, so two months are not equal. Use the last 28 days, split into four 7-day blocks that end on the report date.

Show these items for each player and block:

- The total for the measure
- The number of games in the block
- The number of sessions with data, out of the sessions recorded, such as `5 of 6`

A total with a missing session is too low. Mark it as incomplete. A block with no sessions has no total, so leave it blank instead of showing 0. Do not call a rise or a fall safe or unsafe.

## Calculate it in Python

`rows` has one row for each player, game, and period, with period `game` for the full game. Give it the columns `athlete_id`, `game_date`, `period`, `minutes`, `hi_distance_m`, and any other measures. Write dates as `YYYY-MM-DD`.

```python
import pandas as pd
from scipy import stats

MIN_GAMES = 10  # fewest earlier games for a band

def compare(value, earlier):
    """Compare one value with the same player's earlier games."""
    earlier = earlier.dropna()
    n = len(earlier)
    out = {"value": value, "usual": earlier.mean() if n else None, "games": n,
           "pct_of_usual": None, "low": None, "high": None}
    if pd.isna(value):
        return {**out, "state": "No data"}
    if n and out["usual"] != 0:
        out["pct_of_usual"] = value / out["usual"] * 100
    if n < MIN_GAMES:
        return {**out, "state": f"Fewer than {MIN_GAMES} earlier games"}
    half = stats.t.ppf(0.975, n - 1) * earlier.std(ddof=1) * (1 + 1 / n) ** 0.5
    out["low"], out["high"] = out["usual"] - half, out["usual"] + half
    inside = out["low"] <= value <= out["high"]
    return {**out, "state": "Within usual variation" if inside else "Outside usual variation"}

def game_report(rows, roster, game_date, period, season_start, measures):
    """rows: one row per athlete, game, and period, with period 'game' for the full game."""
    rows = rows[(rows["period"] == period) & (rows["game_date"] >= season_start)].copy()
    rows["hi_m_per_min"] = rows["hi_distance_m"] / rows["minutes"].where(rows["minutes"] > 0)
    if rows.duplicated(["athlete_id", "game_date"]).any():
        raise ValueError("A player has two rows for one date. Give each game its own report.")
    report = []
    for athlete in roster:
        mine = rows[rows["athlete_id"] == athlete]
        today = mine[mine["game_date"] == game_date]
        earlier = mine[(mine["game_date"] < game_date) & (mine["minutes"] > 0)]
        for m in measures + ["hi_m_per_min"]:
            if today.empty:
                line = {"value": None, "state": "Not in the file"}
            elif today["minutes"].iloc[0] == 0:
                line = {"value": None, "state": "Did not play"}
            elif pd.isna(today["minutes"].iloc[0]):
                line = {"value": None, "state": "No data: minutes missing"}
            else:
                line = compare(today[m].iloc[0], earlier[m])
            report.append({"athlete_id": athlete, "measure": m, **line})
    return pd.DataFrame(report)

def page(report, roster):
    """One row per player and one column per measure, ready to print."""
    def cell(r):
        if pd.isna(r["value"]):
            return r["state"]
        usual = f"{r['pct_of_usual']:.0f}% of {r['usual']:,.1f}, n {r['games']:.0f}" if pd.notna(r["pct_of_usual"]) else "no usual"
        return f"{r['value']:,.1f} ({usual}). {r['state']}"
    cells = report.assign(cell=report.apply(cell, axis=1))
    return cells.pivot(index="athlete_id", columns="measure", values="cell").loc[roster, report["measure"].unique()]

def blocks(sessions, last_day, value):
    """Four 7-day totals per athlete. Block 4 ends on last_day."""
    days_ago = (pd.Timestamp(last_day) - pd.to_datetime(sessions["session_date"]).dt.normalize()).dt.days
    recent = sessions[days_ago.between(0, 27)].assign(block=4 - days_ago // 7)
    table = recent.groupby(["athlete_id", "block"]).agg(
        total=(value, lambda v: v.sum(min_count=1)), games=("session_type", lambda t: (t == "game").sum()),
        sessions=(value, "size"), with_data=(value, "count"))
    every = pd.MultiIndex.from_product([sessions["athlete_id"].unique(), [1, 2, 3, 4]], names=["athlete_id", "block"])
    table = table.reindex(every)
    counts = ["games", "sessions", "with_data"]
    table[counts] = table[counts].fillna(0).astype(int)
    return table.reset_index()
```

Call it once for each version. List `roster` in the order you want on the page, by position group and then by player:

```python
measures = ["minutes", "hi_distance_m", "top_speed_kmh", "load_au"]
after_game = game_report(rows, roster, "2026-10-24", "game", "2026-10-01", measures)
after_period_1 = game_report(rows, roster, "2026-10-24", "1", "2026-10-01", measures)
four_weeks = blocks(sessions, "2026-10-31", "load_au")
page(after_game, roster).to_csv("game_report.csv")
```

`sessions` has one row for each player and session, with `athlete_id`, `session_date`, `session_type`, and the measure. Write `game` in `session_type` for games.

## Worked example

This player and all the numbers are made up. The player's 10 earlier games are:

| Game | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 |
|---|---|---|---|---|---|---|---|---|---|---|
| Minutes | 17.5 | 18.6 | 17.0 | 19.4 | 18.2 | 17.8 | 18.9 | 17.1 | 19.2 | 17.6 |
| High-intensity distance (m) | 1,390 | 1,710 | 1,525 | 1,560 | 1,740 | 1,450 | 1,615 | 1,330 | 1,805 | 1,475 |

In the new game, the player played 21.4 minutes and covered 1,890 m at high intensity. The report shows this:

| Measure | This game | Usual | Percent of usual | Usual-variation band | State |
|---|---|---|---|---|---|
| Minutes | 21.4 | 18.1 | 118.0 | 16.1 to 20.2 | Outside usual variation |
| High-intensity distance (m) | 1,890 | 1,560 | 121.2 | 1,189 to 1,931 | Within usual variation |
| High-intensity distance per minute (m/min) | 88.3 | 86.0 | 102.7 | 70.7 to 101.2 | Within usual variation |

The player played more minutes than usual. The distance per minute was close to usual. The extra distance mostly came from the extra minutes.

The 21 percent rise in distance is still inside the band, because this player's distance swings a lot from game to game.

## Common mistakes

These are the mistakes AI tools and spreadsheets make most often in a game report:

- Comparing one period with a full-game usual.
- Including the new game in the player's usual. This pulls the usual toward the new value and hides the change.
- Showing a player who did not play as 0.
- Reading a high total as hard work, without the minutes.
- Comparing players with each other, across positions and roles.
- Coloring a cell red for a big percent, with no band. A noisy measure passes any fixed percent often.
- Adding the columns into one game score. It hides which part changed.
- Writing `tired`, `fresh`, or `ready` beside a number. The data does not show that.

## Example request

> Here is our tracking export for the season and the game report from last night. Make me a one-page sheet with each player's ice time, high-intensity distance, and top speed next to what they usually do.

## Check the result

Run these checks before the report goes out:

- Count the rows. Every player on the game roster has one row, including players with no data.
- Confirm the new game is not in any player's usual.
- Recalculate one player's usual and band by hand.
- Confirm every player who did not play shows `Did not play`, not 0.
- Count the comparisons that have a band. If nothing changed, expect about 5 percent outside by chance. With 20 players and 5 measures, that is about 5 of 100. Print this number on the page.
- Confirm the period version uses only that period's earlier values.
- Send the full page to staff only. Each player gets only their own row.

## Sources

These sources support the facts in this file:

- Gregson W, Drust B, Atkinson G, Di Salvo V. Match-to-match variability of high-speed activities in Premier League soccer. *International Journal of Sports Medicine*. 2010;31(4):237-242. doi:10.1055/s-0030-1247546. Read in abstract form only, 2026-12-30.
- Nosek P, Brownlee TE, Drust B, Andrew M. Feedback of GPS training data within professional English soccer: a comparison of decision making and perceptions between coaches, players and performance staff. *Science and Medicine in Football*. 2021;5(1):35-47. doi:10.1080/24733938.2020.1770320. Read in abstract form only, 2026-12-30.

The sources for the usual-variation band are in [flagging-change.md](flagging-change.md#sources). The authors ran the Python code in this file on made-up data on 2026-12-30.
