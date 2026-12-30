# Match heart rate to tracking data by time

Last checked: 2026-12-30

## What it covers

This file shows how to put heart rate and tracking data from the same session on one clock, and make one row for each shift or drill. Use it when the two devices export samples or events with times.

To join sources by athlete and date only, use [joining-sources.md](joining-sources.md) instead.

## Method

Follow these steps in order:

1. Ask for a sample of each export, with names removed. Ask what clock each device uses, and which time zone each time column is in.
2. Before the session, check each device clock against one reference clock. Use a phone that sets its time from the network. Write down both times.
3. Repeat the check after the session. A clock can run fast or slow, so one check is not enough for a long session.
4. Convert every time to UTC. Use the time zone name, such as `America/Chicago`. See [Convert local times to UTC](#convert-local-times-to-utc).
5. Correct each device's times with its own clock checks.
6. Get the start and the end of each shift or drill, on the corrected clock.
7. Take the heart rate samples from the start up to, but not including, the end.
8. Make one row for each athlete and shift.
9. Show the heart rate coverage on every row.
10. Keep the original times in their own columns.

If nobody checked the clocks, say so in the report. Ask for an event that both systems recorded, such as a button press at the same moment. Do not guess the correction.

Do not line up the two curves by eye. Heart rate rises after the work starts and stays up after it stops. If you slide the curves until they match, you remove that real delay and hide it as a clock error.

### Convert local times to UTC

If a time column already has a zone or a `Z`, read it with `pd.to_datetime(times, utc=True)`. If it holds local time with no zone, name the zone first:

```python
import pandas as pd

local = pd.to_datetime(pd.Series(["2026-10-24 19:03:21"]))
print(local.dt.tz_localize("America/Chicago").dt.tz_convert("UTC").iloc[0])  # 2026-10-25 00:03:21+00:00
```

On the night the clocks go back, one local hour happens twice. The code then stops with an error, because it cannot tell which one you mean. Ask the user, and do not guess.

### Correct the clock

Calculate the error at each check, then remove it from every time:

```text
error          = device time − reference time, in seconds
drift          = (last error − first error) ÷ device seconds between the checks
corrected time = device time − (first error + drift × device seconds since the first check)
```

A device that is 42 seconds fast at the start and 45 seconds fast an hour later has drifted 3 seconds. This method assumes the drift is steady. With one check, the drift is taken as zero, so say that the drift is unknown.

### Make one row for each shift

Use this Python code. `shifts` has the columns `athlete_id`, `shift`, `start`, `end`, and `hi_distance_m`. `heart` has `athlete_id`, `time`, and `hr_bpm`. All times are in UTC and corrected. `every_s` is the number of seconds between heart rate samples. `threshold` is a heart rate for each athlete, which the user sets:

```python
import pandas as pd

def to_reference(times, checks):
    """Correct device times. checks: device_time and reference_time, both UTC, one row per clock check."""
    checks = checks.sort_values("device_time")
    seconds = lambda t: (t - checks["device_time"].iloc[0]).dt.total_seconds()
    error = (checks["device_time"] - checks["reference_time"]).dt.total_seconds()
    first, last = error.iloc[0], error.iloc[-1]
    span = seconds(checks["device_time"]).iloc[-1]
    drift = (last - first) / span if span else 0
    return times - pd.to_timedelta(first + drift * seconds(times), unit="s")

def heart_rate_by_shift(shifts, heart, every_s, threshold):
    """One row per shift. A sample counts from the shift start up to, not including, its end."""
    heart = heart.assign(hr_bpm=heart["hr_bpm"].where(heart["hr_bpm"] > 0))  # 0 means a lost signal
    out = []
    for s in shifts.itertuples():
        h = heart[(heart["athlete_id"] == s.athlete_id) & (heart["time"] >= s.start) & (heart["time"] < s.end)]["hr_bpm"].dropna()
        length = (s.end - s.start).total_seconds()
        out.append({"athlete_id": s.athlete_id, "shift": s.shift, "shift_s": length,
                    "hi_distance_m": s.hi_distance_m, "mean_hr": h.mean(), "peak_hr": h.max(),
                    "s_above": (h >= threshold[s.athlete_id]).sum() * every_s if len(h) else None,
                    "coverage_pct": len(h) * every_s / length * 100})
    return pd.DataFrame(out)
```

A heart rate of 0 means the strap lost its signal, so the code counts it as missing. Coverage above 100 percent means the file repeats samples, or `every_s` is wrong. Fix that first.

A row with low coverage has too little heart rate data to trust. Ask the user for the lowest coverage they accept, and mark the rows below it. Seconds above a heart rate come out too low when samples are missing.

### Expect shift length to drive both measures

A longer shift gives more distance and more time at a high heart rate. The two measures then rise together, even when neither tells you about the other.

A study of 122 player-games in professional ice hockey is consistent with this. Total accelerations and time above 85 percent of maximal heart rate had a within-player correlation of 0.76, with a 95 percent interval of 0.44 to 0.91. Per minute of ice time, it was 0.44, with an interval of −0.05 to 0.76 (Rago et al., 2022). The intervals overlap, and the study did not test whether shift length was the cause.

Follow these rules when the user asks how the two measures relate:

- Show the correlation of the totals and of the per-minute values, side by side.
- Calculate it within each athlete. Pooled rows mix differences between athletes with changes within an athlete.
- Show the number of shifts and the number of athletes.
- Do not say that heart rate proves the tracking value right, or the reverse. They measure different things.
- Do not judge effort on one short shift from its heart rate. The heart rate may not have caught up before the shift ended.

## Worked example

This example is made up: one player, 12 shifts, and one heart rate sample each second. The heart rate device was 42 seconds fast at the start and 45 seconds fast an hour later. The heart rate threshold is 170 bpm.

The code gives these results before and after the clock correction:

| Result across the 12 shifts | Not corrected | Corrected |
|---|---|---|
| Mean of the shift mean heart rates (bpm) | 115.3 | 153.1 |
| Total time at or above 170 bpm (s) | 0 | 163 |

An error under one minute moved the heart rate off the shift that caused it. Coverage was 100 percent in both cases, so coverage does not reveal a clock error.

After the correction, the code gives these values for the 12 shifts:

| Shift | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| Length (s) | 32 | 41 | 38 | 55 | 47 | 62 | 35 | 70 | 44 | 58 | 51 | 66 |
| High-intensity distance (m) | 47 | 68 | 63 | 76 | 67 | 86 | 54 | 102 | 69 | 69 | 87 | 96 |
| Mean heart rate (bpm) | 140.6 | 149.0 | 147.7 | 156.1 | 152.7 | 159.1 | 146.2 | 161.5 | 151.5 | 157.5 | 154.7 | 160.5 |
| Time at or above 170 bpm (s) | 0 | 4 | 1 | 18 | 10 | 25 | 0 | 33 | 8 | 21 | 14 | 29 |

They give these correlations:

| Pair | Correlation |
|---|---|
| Shift length and high-intensity distance | 0.92 |
| Shift length and time at or above 170 bpm | 0.99 |
| High-intensity distance and time at or above 170 bpm, totals | 0.90 |
| High-intensity distance and time at or above 170 bpm, per minute | −0.51 |

The strong link between the totals came from shift length. It did not hold per minute. With 12 made-up shifts, the per-minute value shows only that the link can disappear.

## Common mistakes

These are the mistakes AI tools and spreadsheets make most often when they match two devices by time:

- Trusting that two devices show the same time.
- Mixing a UTC column with a local time column. The error is then a whole number of hours, or 30 or 45 minutes in some places.
- Matching the game clock to a device clock. The game clock stops, and a device clock does not.
- Checking the clock once, then using it for a long session or a whole season.
- Using a nearest-time join with no limit, so a missing stretch borrows values from minutes away.
- Counting a sample at the exact end of one shift in two shifts.
- Filling a gap in the heart rate with 0, which lowers the mean.
- Reporting a correlation of totals as proof that two devices agree.

## Example request

> I have heart rate from a chest strap and skating data from our tracking system for the same practice. Line them up and give me one row per shift with distance, average heart rate, and time above 170.

## Check the result

Run these checks on the result:

- Confirm the correction gives zero error at each clock check.
- Count the rows. There is one for each athlete and shift, including shifts with no heart rate.
- Pick one shift. Find its samples in the original file and calculate the mean by hand.
- Plot heart rate and speed for one athlete on the corrected clock. Heart rate should rise after the work starts, not before it.
- List the shifts below the coverage limit.
- State the time zone, the clock corrections, and the threshold beside the table.

## Sources

This source supports the figures in this file:

- Rago V, Muschinsky A, Deylami K, Vigh-Larsen JF, Mohr M. Game demands of a professional ice hockey team with special emphasis on fatigue development and playing position. *Journal of Human Kinetics*. 2022;84:195-205. doi:10.2478/hukin-2022-000078. Read in part, 2026-12-30: the abstract, the results, and table 3.

The clock method is practical guidance from the authors. They ran the Python code in this file on made-up data on 2026-12-30.
