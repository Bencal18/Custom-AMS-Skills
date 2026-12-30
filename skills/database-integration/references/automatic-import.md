# Pull vendor data automatically

Last checked: 2026-12-30

## What it covers

This file is one complete example of an automatic import. A script asks a vendor's system for new results, saves the reply, checks it, loads it into PostgreSQL, and sends an alert if anything goes wrong. A report tool then refreshes from the database.

The script asks through the vendor's API (application programming interface), which lets one program request data from another. The vendor here is made up. Every vendor's API differs, so the parts to change are marked.

It uses the tables and the merge SQL from [connect-and-load.md](connect-and-load.md). Create those first, and load one file by hand before you automate anything.

## Method

### Keep keys out of the chat

An API key works like a password. It opens every athlete record it can reach. Follow these rules when an AI tool helps you:

- Never paste a key, a password, or a webhook address into the chat. A webhook address lets anyone who has it post to your channel.
- Never paste a real reply from the vendor. It holds athlete data. Paste the field names and one made-up record.
- Let the AI write the script with names in place of the secrets, as below. Put the real values into the secrets store yourself.
- If a key does reach a chat, an email, or a shared file, revoke it at the vendor and create a new one.

The script reads its secrets from environment variables, which are named values that the computer gives to a program when it starts. Set these:

| Name | Holds |
|---|---|
| `VENDOR_API_URL` | The address of the vendor's results page for programs |
| `VENDOR_API_KEY` | The vendor key |
| `ALERT_WEBHOOK_URL` | The address that posts a message to your staff channel |
| `PGHOST`, `PGPORT`, `PGDATABASE`, `PGUSER`, `PGPASSWORD`, `PGSSLMODE` | The database connection, which `psql` reads by itself |

Load them from the secrets store your organization approves. Set `PGSSLMODE` to `verify-full` for a hosted database when you can. Use a direct or session connection, not a transaction pooler, because the load holds a lock while it runs.

### Ask the vendor these questions

Find the answers in the vendor's API guide, or ask their support:

- Does our plan include API access, and who can create a key?
- How does the script send the key?
- Can we ask by the date a record changed? If so, ask by that date. The example asks by session date, so it misses an edit to an older session.
- How does the API split a long reply into pages, and does it give a total count?
- How many requests can we send each minute?
- What time zone are the times in, and what unit is each value in?
- What does a missing value look like?

### Set up the folder

Make one folder on a computer or server that your organization approves and that is on at import time. Install Python 3.9 or newer and `psql`. On Windows, also run `pip install tzdata`, because the script needs time zone names. Put these files in the folder:

| File | Holds |
|---|---|
| `pull.py` | The script below |
| `load.sql` | The load SQL below |
| `merge_staging.sql` | The `merge-staging` SQL from [connect-and-load.md](connect-and-load.md#move-staging-into-the-measures-table), unchanged |
| `source_ids.csv` | The columns `source`, `source_athlete_id`, and `athlete_id`, with one row for each athlete in each device |

The script adds a `raw` folder, with one folder inside it for each run. It holds athlete data, so keep the whole folder in approved, encrypted storage.

### Create the import log

Run this SQL once, as the database owner. The log records every load that finished, so a report can show the time of the last one:

```sql
-- import-log
create table ams.import_log (
  source               text not null,
  finished_at          timestamptz not null default now(),
  rows_in_file         integer not null,
  rows_added           integer not null,
  rows_held            integer not null,
  rows_already_stored  integer not null
);
alter table ams.import_log enable row level security;
grant select on ams.import_log to ams_report;
create policy report_reads_import_log on ams.import_log
  for select to ams_report using (true);
```

This needs the `ams_report` role from [secure-and-back-up.md](secure-and-back-up.md#create-a-read-only-role-for-reports).

### Save the load SQL

Save this as `load.sql`. It empties staging, loads the file you give it, stops if any row fails a check, merges the rows, and writes the log:

```sql
-- load-job
\set ON_ERROR_STOP on
-- Wait for any other import to finish, because all imports share one staging table.
select pg_advisory_lock(1);
truncate ams.measures_staging;
\copy ams.measures_staging from pstdin with (format csv, header match, null 'NA')

-- Stop if any row fails a check.
do $$
declare bad integer;
begin
  select count(*) into bad
  from ams.measures_staging s
  left join ams.athletes a using (athlete_id)
  left join ams.measure_dictionary d using (measure_name)
  where a.athlete_id is null
     or d.measure_name is null
     or d.unit is distinct from s.unit
     or s.measure_date is null or s.measure_date > current_date + 1
     or (s.value is null and coalesce(s.status, 'ok') = 'ok')
     or s.session_id is null or s.trial_number is null or s.source is null
     or s.side is null or s.side not in ('left', 'right', 'bilateral');
  if bad > 0 then
    raise exception '% staging rows failed a check. Nothing was loaded.', bad;
  end if;

  -- The same vendor result under another athlete or date would count twice.
  select count(*) into bad
  from ams.measures_staging s
  join ams.measures m using (source, source_record_id, measure_name, side, trial_number)
  where (s.athlete_id, s.measure_date) <> (m.athlete_id, m.measure_date);
  if bad > 0 then
    raise exception '% results moved to another athlete or date at the vendor. Nothing was loaded.', bad;
  end if;
end $$;

select count(*) as rows_before from ams.measures \gset
\ir merge_staging.sql

insert into ams.import_log (source, rows_in_file, rows_added, rows_held, rows_already_stored)
select source, n, added, held, n - added - held
from (
  select min(s.source) as source, count(*) as n,
         (select count(*) from ams.measures) - :rows_before as added,
         count(*) filter (where exists (
           select 1 from ams.import_conflicts c
           where c.resolved_on is null
             and (c.athlete_id, c.measure_date, c.session_id, c.measure_name, c.side, c.trial_number, c.source)
               = (s.athlete_id, s.measure_date, s.session_id, s.measure_name, s.side, s.trial_number, s.source))) as held
  from ams.measures_staging s
) counts
where n > 0;
```

If the vendor moves a result to another athlete or another date, the load stops, because the old row would stay and the session would count twice. Compare the stored row with the vendor's, correct the stored row with the user's approval, and run the script again.

It allows a date of tomorrow, because a hosted database often runs on UTC, and your local date can be a day ahead of it.

### Save the script

Save this as `pull.py`. Change the block near the top for your vendor. Then change `get_page` and `pull` to match how the vendor sends keys and pages, and change the field names in `transform`:

```python
"""Pull results from a vendor API and load them into the database."""
import argparse, csv, json, os, subprocess, sys, traceback, urllib.parse, urllib.request
from datetime import datetime, timedelta
from decimal import Decimal
from pathlib import Path
from zoneinfo import ZoneInfo

# Change this block for your vendor. The vendor's API guide has the answers.
SOURCE = "tracking_api"
ZONE = ZoneInfo("America/Chicago")   # where the sessions take place
OVERLAP_DAYS = 3                     # pull recent days again, to catch late edits
MEASURES = {                         # vendor field: (measure_name, unit, multiply by)
    "distance_km": ("total_distance", "m", 1000),
    "top_speed_ms": ("top_speed", "m/s", 1),
}
COLUMNS = ["athlete_id", "measure_date", "session_id", "measure_name", "side", "trial_number",
           "value", "unit", "status", "source", "source_record_id"]


class ImportProblem(Exception):
    """A problem with a message that is safe to send. Never put a secret or an athlete in it."""


def get_page(first, last, page):
    query = urllib.parse.urlencode({"from": first, "to": last, "page": page})
    request = urllib.request.Request(
        os.environ["VENDOR_API_URL"].strip() + "?" + query,
        headers={"Authorization": "Bearer " + os.environ["VENDOR_API_KEY"].strip()})
    with urllib.request.urlopen(request, timeout=60) as reply:
        return reply.read()


def pull(first, last):
    """Save every page unchanged, then return the records and the folder."""
    folder = Path("raw") / datetime.now().strftime("%Y%m%dT%H%M%S%f")
    folder.mkdir(parents=True)
    records, page = [], 1
    while page:
        body = get_page(first, last, page)
        (folder / f"page-{page}.json").write_bytes(body)
        reply = json.loads(body, parse_float=Decimal)
        records += reply["data"]
        page = reply["next_page"]
    if len(records) != reply["total"]:
        raise ImportProblem(f"The API reported {reply['total']} records and sent {len(records)}.")
    return records, folder


def transform(records):
    """Turn vendor records into staging rows. Return the rows and the unknown IDs."""
    with open("source_ids.csv", newline="", encoding="utf-8-sig") as f:
        ids = {r["source_athlete_id"]: r["athlete_id"] for r in csv.DictReader(f) if r["source"] == SOURCE}
    rows, unknown = [], set()
    for r in records:
        athlete = ids.get(str(r["athlete"]))
        if athlete is None:
            unknown.add(str(r["athlete"]))
            continue
        started = datetime.fromisoformat(r["started_at"].replace("Z", "+00:00"))
        if started.tzinfo is None:
            raise ImportProblem("The vendor's times have no time zone. Ask the vendor which one they use.")
        for field, (name, unit, factor) in MEASURES.items():
            if r[field] is None:
                continue
            rows.append([athlete, started.astimezone(ZONE).date(), r["session"], name, "bilateral", 1,
                         Decimal(str(r[field])) * factor, unit, "ok", SOURCE, r["id"]])
    return rows, unknown


def main():
    today = datetime.now(ZONE).date()
    parser = argparse.ArgumentParser()
    parser.add_argument("--from", dest="first", default=str(today - timedelta(days=OVERLAP_DAYS)))
    parser.add_argument("--to", dest="last", default=str(today))
    args = parser.parse_args()
    records, folder = pull(args.first, args.last)
    if not records:
        raise ImportProblem(f"No records from {args.first} to {args.last}.")
    rows, unknown = transform(records)
    if not rows and not unknown:
        raise ImportProblem("Records arrived, but every value was blank.")
    if rows:
        path = folder / "staging.csv"
        with open(path, "w", newline="") as f:
            csv.writer(f).writerows([COLUMNS] + rows)
        with open(path) as f:
            result = subprocess.run(["psql", "-X", "-f", "load.sql"], stdin=f, timeout=900)
        if result.returncode != 0:
            raise ImportProblem("The database did not accept the file. Read the log for the reason.")
    if unknown:
        raise ImportProblem(f"Loaded the known athletes, but {len(unknown)} vendor athlete IDs are not in source_ids.csv.")


def alert(text):
    body = json.dumps({"text": text}).encode()
    request = urllib.request.Request(os.environ["ALERT_WEBHOOK_URL"].strip(), data=body,
                                     headers={"Content-Type": "application/json"})
    urllib.request.urlopen(request, timeout=60)


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        if isinstance(error, ImportProblem):
            text = str(error)
        else:  # Other messages can hold a secret, so give only the kind of error and the line.
            line = [f.lineno for f in traceback.extract_tb(error.__traceback__) if f.filename == __file__][-1]
            text = f"{type(error).__name__} {getattr(error, 'code', '')} at line {line} of pull.py"
        print(text, file=sys.stderr)
        try:
            alert(f"Import from {SOURCE} needs attention: {text}")
        except Exception:
            print("The alert could not be sent.", file=sys.stderr)
        sys.exit(1)
```

The script follows these rules:

- It saves each reply unchanged before it does anything else. You can rebuild from those files.
- It asks for the last 3 days each time. The merge skips rows that are already stored, and holds a value the vendor changed.
- It compares the number of records with the total the vendor reports, so a lost page stops the import.
- It leaves out missing values. If your vendor gives a reason for a missing value, change `transform` to add the row with `NA` as the value and the reason in `status`.
- It loads the known athletes, then sends an alert about vendor IDs it does not know.
- It never prints the key or puts an athlete in an alert. For an unexpected error, it gives only the kind of error and the line number.

### Test it with made-up data

Use a test database first. Run the script by hand:

```bash
python3 pull.py --from 2026-10-01 --to 2026-10-03
```

Then test each failure on purpose. Use the list under [Check the result](#check-the-result).

### Run it on a schedule

Schedule the script to finish before staff need the report. On Linux or a Mac, this `cron` line runs it at 06:20 each day. It starts `run.sh`, shown after it:

```text
20 6 * * * /path/to/ams-import/run.sh >> /path/to/ams-import/import.log 2>&1
```

Save this as `run.sh`. Ask your IT staff which command gives a script its values from your secrets store, and put it where the comment is:

```bash
#!/bin/bash
cd /path/to/ams-import || exit 1
# Put the command from your secrets store here. It must set and export the names in the table above.
python3 pull.py
```

On Windows, use Task Scheduler. Run the job under an account the organization owns, not a personal one.

The alert covers a failed import. It does not cover a computer that is off, because then nothing runs. So show the time of the last import on every report:

```sql
-- last-import
select source, max(finished_at) as last_import
from ams.import_log
group by source;
```

The script looks back only 3 days. After missed or failed days, run it by hand from the date of the last good import, or the sessions in the gap never arrive:

```bash
python3 pull.py --from 2026-10-04
```

On days with no sessions, the script still finds the earlier sessions in its 3-day window. In a longer break it sends an alert that it found no records. Pause the schedule for a planned break. When you start it again, run it by hand from the date you paused it.

### Refresh the report

Connect the report as [connect-and-load.md](connect-and-load.md#connect-a-report-tool) shows, with the read-only role. Set its scheduled refresh for after the import normally finishes, such as 06:40 for a 06:20 import. The refresh does not know whether the import worked, so the last import time on the page matters.

Show the rows in `ams.held_tests` on the report too. A held value means the vendor changed a number, and a person must choose.

### Move old Google Sheets data in

Load the history once, before you start the schedule. A person can do this from exported files, so no key is needed. Follow these steps:

1. Make a copy of the spreadsheet, and work from the copy.
2. Replace each name with your `athlete_id`. Never match on names alone. Ask about each unclear one.
3. Write each date as `YYYY-MM-DD`, and check that the day and the month did not swap.
4. Download each tab as a CSV file, with **File**, then **Download**, then **Comma Separated Values**. Name it `sheet.csv`. Repeat steps 4 to 7 for each tab.
5. Turn the columns into rows with the script below. Change the `names` block to your columns. Check the list of columns it left out.
6. Load the file with `psql -X -f load.sql < sheet_staging.csv`.
7. Compare the counts, and check five values against the original sheet. The first load must show 0 rows already stored.
8. Make the old sheet read-only, so nobody keeps adding to it.

```python
import pandas as pd

names = {"Distance (m)": ("total_distance", "m"), "Top speed (m/s)": ("top_speed", "m/s")}
wide = pd.read_csv("sheet.csv", dtype=str)
long = wide.melt(id_vars=["athlete_id", "date"], value_vars=list(names), var_name="column")
long["value"] = pd.to_numeric(long["value"].str.replace(",", "").str.strip().replace("", None))
long = long.dropna(subset=["value"])
out = pd.DataFrame({
    "athlete_id": long["athlete_id"],
    "measure_date": pd.to_datetime(long["date"], format="%Y-%m-%d").dt.date,
    "session_id": "none",
    "measure_name": long["column"].map(lambda c: names[c][0]),
    "side": "bilateral", "trial_number": 1, "value": long["value"],
    "unit": long["column"].map(lambda c: names[c][1]),
    "status": "ok", "source": "google_sheets", "source_record_id": "NA"})
out.to_csv("sheet_staging.csv", index=False)
left_out = [c for c in wide.columns if c not in ["athlete_id", "date", *names]]
print("Columns left out:", ", ".join(left_out) or "none")
print(f"{len(wide)} sheet rows, {len(out)} values, {len(wide) * len(names) - len(out)} blank cells")
```

The script removes commas from numbers, so `8,200` becomes 8200. If your sheet uses a comma as the decimal mark, change that line first, or `8,2` becomes 82. The script stops if a cell holds text, such as `n/a` typed with a note, so you can fix it.

It writes `none` for the session. If an athlete has two sessions on one date, the database cannot tell them apart. It holds both values when they differ, and keeps only one when they are the same. Give each session its own ID before you load.

If the sheet and the vendor both hold the same sessions, load only one of them. The database keeps two sources as separate rows, so a total would count the session twice.

## Common mistakes

These are the mistakes AI tools and staff make most often with automatic imports:

- Writing the key in the script, then sharing the script.
- Reading only the first page of results.
- Taking the date from a UTC time. An evening session lands on the next day.
- Sending no alert when the vendor returns nothing.
- Treating no alert as proof that the import ran.
- Asking only for yesterday, so a late edit never arrives.
- Replacing stored values with new ones without telling anyone.
- Running the job from one person's laptop.
- Leaving a gap after the computer was off for longer than the days the script looks back.

## Example request

> Our tracking vendor has an API. Set up something that pulls new sessions into our database every morning, updates the dashboard, and tells me if it breaks. I do not want to paste the key here.

## Check the result

Run these checks with made-up data, on a small test server that copies the vendor's reply format. Ask the person who looks after the script to set it up, or ask the AI tool to write one:

- Run the import twice. Confirm the second run adds zero rows.
- Change one value at the vendor. Confirm the stored value stays, and `ams.held_tests` lists both.
- Add an athlete who is not in `source_ids.csv`. Confirm the other athletes load, and an alert arrives.
- Return no records. Confirm an alert arrives.
- Report a total that is one too high. Confirm nothing loads, and an alert arrives.
- Use a wrong unit. Confirm nothing loads, and an alert arrives.
- Return records with only blank values. Confirm an alert arrives.
- Move one result to another date at the vendor. Confirm nothing loads, and an alert arrives.
- Use a wrong key. Confirm an alert arrives.
- Put a space or a line break inside the key, so the request fails. Confirm the key is not in the alert.
- Search the folder, the log, and the alerts for the key. Confirm it is not there.
- Pick one evening session. Confirm its date is the local date.

## Sources

The method is practical guidance from the authors. This page supports one fact in it:

- Python Software Foundation. zoneinfo: IANA time zone support. https://docs.python.org/3/library/zoneinfo.html. Added in Python 3.9. Windows has no built-in time zone data that it can use, so it needs the `tzdata` package.

The authors ran the Python and SQL code in this file, and every item under [Check the result](#check-the-result), on a Mac with PostgreSQL 17 and a made-up vendor server on 2026-12-30. They did not run it against a real vendor, on a hosted database, on Windows, or on a schedule. They did not test the report refresh.
