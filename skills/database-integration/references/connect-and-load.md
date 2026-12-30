# Load data and connect reports

Last checked: 2026-12-29

## What it covers

This file shows how to create the tables, load a CSV export, repeat a load without doubled rows, hold conflicting values, and connect a report tool. The SQL is for PostgreSQL 15 or newer, which covers Supabase and Neon.

The tables follow the `ams-data-setup` layout, with two changes. The `group` column is named `team`, because `group` is a reserved word in SQL. The sessions and source ID tables are left out, because loading measures does not need them in the database. Add them when a report does.

## Method

### Create the tables

Run this SQL once, as the database owner:

```sql
-- create-tables
create schema if not exists ams;

create table ams.athletes (
  athlete_id  text primary key,
  team        text not null,
  start_date  date not null,
  end_date    date,
  status      text not null default 'active'
);

-- Names stay apart, so reports can run without them.
create table ams.athlete_names (
  athlete_id  text primary key references ams.athletes,
  name        text not null
);

create table ams.measure_dictionary (
  measure_name  text primary key,
  unit          text not null,
  definition    text not null
);

create table ams.measures (
  athlete_id        text not null references ams.athletes,
  measure_date      date not null,
  session_id        text not null default 'none',
  measure_name      text not null references ams.measure_dictionary,
  side              text not null check (side in ('left', 'right', 'bilateral')),
  trial_number      integer not null default 1,
  value             numeric,
  unit              text not null,
  status            text not null default 'ok',
  source            text not null,
  source_record_id  text,
  imported_on       date not null default current_date,
  primary key (athlete_id, measure_date, session_id, measure_name, side, trial_number, source)
);

-- Each export lands here first.
create table ams.measures_staging (
  athlete_id        text,
  measure_date      date,
  session_id        text,
  measure_name      text,
  side              text,
  trial_number      integer,
  value             numeric,
  unit              text,
  status            text,
  source            text,
  source_record_id  text
);

-- Values that disagree wait here for a person to decide.
create table ams.import_conflicts (
  athlete_id    text not null,
  measure_date  date not null,
  session_id    text not null,
  measure_name  text not null,
  side          text not null,
  trial_number  integer not null,
  source        text not null,
  value         numeric,
  status        text not null,
  found_on      date not null default current_date,
  resolved_on   date,
  unique nulls not distinct
    (athlete_id, measure_date, session_id, measure_name, side, trial_number, source, value, status)
);
```

The primary key on `ams.measures` is what stops doubled rows. The database refuses a second row with the same athlete, date, session, measure, side, trial, and source.

### Prepare the CSV file

Convert each device export to these columns, in this order:

```text
athlete_id,measure_date,session_id,measure_name,side,trial_number,value,unit,status,source,source_record_id
```

Leave out `imported_on`, because the database fills it in. Follow these rules for the values:

- Map the device's athlete ID to your `athlete_id`. Use your source ID table, which lists each athlete's ID in each device. Never match on names.
- Write dates as `YYYY-MM-DD`, in the local date of the session.
- Write `none` for a missing session, and `bilateral` for a measure with no side.
- Write `NA` for a missing value, and put the reason in `status`. If you do not know the reason, leave the row out. Do not invent one.
- Convert each measure to the unit in the dictionary.

### Load the reference tables first

The measures table accepts only athletes and measures it knows. Load `ams.athletes`, then `ams.athlete_names`, then `ams.measure_dictionary`, each from its own CSV file. In psql, the first one looks like this:

```sql
\copy ams.athletes from 'athletes.csv' with (format csv, header match, null 'NA')
```

Add new athletes and new measures here before you load their results.

### Load the file into staging

Empty staging before every load, whichever way you load the file. Rows left from an earlier try look like conflicts:

```sql
truncate ams.measures_staging;
```

`truncate` deletes every row in the table you name. Check that the name ends in `_staging`. Then load the file in one of these ways:

- **psql, for any PostgreSQL host:** psql is the free PostgreSQL command line tool. Run the command below.
- **Supabase dashboard:** open the table, choose **Insert**, then **Import data from CSV**. The size limit is 100 MB. Leave a missing value blank in the file, because this path may not read `NA` as missing.
- **Python or R:** use a PostgreSQL library, and read the connection string from a secrets store.

```sql
-- load-staging
\copy ams.measures_staging from 'export.csv' with (format csv, header match, null 'NA')
```

`header match` stops the load if a column is missing, renamed, or out of order.

### Check staging before you move it

Run this query. Every count must be zero:

```sql
-- check-staging
select
  count(*) filter (where a.athlete_id is null)      as unknown_athlete,
  count(*) filter (where d.measure_name is null)    as unknown_measure,
  count(*) filter (where d.unit is distinct from s.unit
                     and d.measure_name is not null) as wrong_unit,
  count(*) filter (where s.measure_date > current_date) as future_date,
  count(*) filter (where s.value is null
                     and coalesce(s.status, 'ok') = 'ok') as missing_without_reason,
  count(*) filter (where s.measure_date is null or s.session_id is null
                     or s.side is null or s.trial_number is null
                     or s.source is null)           as empty_key,
  count(*) filter (where s.side not in ('left', 'right', 'bilateral')) as wrong_side
from ams.measures_staging s
left join ams.athletes a using (athlete_id)
left join ams.measure_dictionary d using (measure_name);
```

If a count is not zero, stop. Fix the file or the reference table, empty staging, and load it again.

### Move staging into the measures table

This SQL adds new rows, skips exact repeats, and holds conflicts. A conflict is the same key with a different value or a different status, such as a trial the vendor later marked invalid. It runs as one transaction, so it either finishes or changes nothing:

```sql
-- merge-staging
begin;

-- 1. Record every version of a key that has more than one.
with versions as (
  select athlete_id, measure_date, session_id, measure_name, side,
         trial_number, source, value, coalesce(status, 'ok') as status
  from ams.measures_staging
  union
  select m.athlete_id, m.measure_date, m.session_id, m.measure_name, m.side,
         m.trial_number, m.source, m.value, m.status
  from ams.measures m
  join ams.measures_staging s
    using (athlete_id, measure_date, session_id, measure_name, side, trial_number, source)
  where m.status <> 'held'
  union
  select c.athlete_id, c.measure_date, c.session_id, c.measure_name, c.side,
         c.trial_number, c.source, c.value, c.status
  from ams.import_conflicts c
  join ams.measures_staging s
    using (athlete_id, measure_date, session_id, measure_name, side, trial_number, source)
),
counted as (
  select *, count(*) over (partition by athlete_id, measure_date, session_id,
                           measure_name, side, trial_number, source) as n
  from versions
),
new_conflicts as (
  insert into ams.import_conflicts
    (athlete_id, measure_date, session_id, measure_name, side, trial_number,
     source, value, status)
  select athlete_id, measure_date, session_id, measure_name, side,
         trial_number, source, value, status
  from counted where n > 1
  on conflict do nothing
  returning *
)
-- 2. Mark the stored row as held.
update ams.measures m
set status = 'held'
from (select distinct athlete_id, measure_date, session_id, measure_name, side,
             trial_number, source from new_conflicts) c
where (m.athlete_id, m.measure_date, m.session_id, m.measure_name, m.side,
       m.trial_number, m.source)
    = (c.athlete_id, c.measure_date, c.session_id, c.measure_name, c.side,
       c.trial_number, c.source);

-- 3. Add new rows that have no conflict, and report the counts.
with added as (
  insert into ams.measures
    (athlete_id, measure_date, session_id, measure_name, side, trial_number,
     value, unit, status, source, source_record_id)
  select s.athlete_id, s.measure_date, s.session_id, s.measure_name, s.side,
         s.trial_number, s.value, s.unit, coalesce(s.status, 'ok'), s.source,
         s.source_record_id
  from ams.measures_staging s
  where not exists (
    select 1 from ams.import_conflicts c
    where (c.athlete_id, c.measure_date, c.session_id, c.measure_name, c.side,
           c.trial_number, c.source)
        = (s.athlete_id, s.measure_date, s.session_id, s.measure_name, s.side,
           s.trial_number, s.source))
  on conflict do nothing
  returning 1
),
counts as (
  select
    (select count(*) from ams.measures_staging) as rows_in_file,
    (select count(*) from added) as rows_added,
    (select count(*) from ams.measures_staging s where exists (
      select 1 from ams.import_conflicts c
      where c.resolved_on is null
        and (c.athlete_id, c.measure_date, c.session_id, c.measure_name, c.side,
             c.trial_number, c.source)
          = (s.athlete_id, s.measure_date, s.session_id, s.measure_name, s.side,
             s.trial_number, s.source))) as rows_held
)
select *, rows_in_file - rows_added - rows_held as rows_already_stored
from counts;

commit;
```

The last query returns the rows in the file, the rows added, the rows held, and the rows already stored. Record all four in your import log.

A row with no `source_record_id` that repeats a stored row counts as already stored. It is usually the same export loaded twice, but it can be a second real trial with the wrong trial number. List these rows before the merge, and show them to the user:

```sql
-- repeats-without-id
select s.*
from ams.measures_staging s
join ams.measures m
  using (athlete_id, measure_date, session_id, measure_name, side, trial_number, source)
where s.source_record_id is null
  and s.value is not distinct from m.value
  and coalesce(s.status, 'ok') = m.status;
```

Do not replace this with `on conflict do update`. That keeps the newest value and hides that the two values disagreed.

### Resolve a conflict

List every conflict that still needs a decision:

```sql
-- held-tests
create view ams.held_tests with (security_invoker = true) as
select athlete_id, measure_date, session_id, measure_name, side, trial_number,
       source, array_agg(value) as candidate_values,
       array_agg(status) as candidate_statuses
from ams.import_conflicts
group by athlete_id, measure_date, session_id, measure_name, side, trial_number, source
having bool_or(resolved_on is null);
```

Show the user every candidate for each row in `ams.held_tests`. Ask which one is correct. Do not pick one. Then save the answer. This example settles one jump test at 39.9 cm:

```sql
-- resolve-conflict
begin;
insert into ams.measures
  (athlete_id, measure_date, session_id, measure_name, side, trial_number,
   source, value, unit, status)
values ('A0001', '2026-10-02', 'S1', 'cmj_jump_height', 'bilateral', 1,
        'fp', 39.9, 'cm', 'ok')
on conflict (athlete_id, measure_date, session_id, measure_name, side,
             trial_number, source)
do update set value = excluded.value, status = excluded.status;

-- Record the chosen value too, in case it is not one of the candidates.
insert into ams.import_conflicts
  (athlete_id, measure_date, session_id, measure_name, side, trial_number,
   source, value, status)
values ('A0001', '2026-10-02', 'S1', 'cmj_jump_height', 'bilateral', 1,
        'fp', 39.9, 'ok')
on conflict do nothing;

update ams.import_conflicts
set resolved_on = current_date
where (athlete_id, measure_date, session_id, measure_name, side, trial_number, source)
    = ('A0001', '2026-10-02', 'S1', 'cmj_jump_height', 'bilateral', 1, 'fp');
commit;
```

Keep the settled rows in `ams.import_conflicts`. They stop the same old values from raising the conflict again.

### Leave held rows out of reports

Give reports a view, which is a saved query, that shows only usable rows:

```sql
-- report-view
create view ams.measures_report with (security_invoker = true) as
select m.athlete_id, a.team, m.measure_date, m.session_id, m.measure_name,
       m.side, m.trial_number, m.value, m.unit, m.source
from ams.measures m
join ams.athletes a using (athlete_id)
where m.status = 'ok';
```

Show the rows of `ams.held_tests` on the report as pending, so nobody mistakes a held test for a missed one.

### Connect a report tool

Get the host, port, database, and user from the vendor's connection page. Use the read-only role from [secure-and-back-up.md](secure-and-back-up.md), and connect to `ams.measures_report`. That view leaves out missing values, so to count who has no result, also read `ams.athletes` and the `status` column of `ams.measures`. If you have a separate layer of calculated metrics, connect reports to that layer instead.

- **Power BI:** choose **Get data**, then **PostgreSQL database**. Use **Import** mode with a scheduled refresh. Import reads the database only at each refresh, which saves free plan limits.
- **Tableau:** choose the PostgreSQL connector, and use an extract. Check that your Tableau edition includes the connector.
- **Python or R:** read the connection string from a secrets store or an environment variable. Never write it in the script.

These connection details cause most failures:

- **Supabase:** a direct connection needs IPv6, a newer internet address type that many networks lack. Use the **Session pooler** string on port 5432 for report tools. With your own role, the user name is the role, a period, and the project reference, such as `ams_report.<project-ref>`.
- **Encryption:** never accept a prompt to connect without encryption. If Power BI shows one, stop. Your computer may need the server's certificate first. Supabase lets you download it from the database settings page. Ask IT to install it.
- **Neon:** every connection must use SSL, which encrypts it. Use `sslmode=verify-full` when the tool supports it. The first query after an idle period is slower, because the database has to wake.

### Adapt the SQL to another database

Keep the same tables, the same key, and the same order: stage, check, hold conflicts, insert. Change these parts:

- **MySQL:** it has no `on conflict`. Do not use `insert ignore`, because it also hides other errors. Insert only rows with no match.
- **SQLite:** it supports `on conflict do nothing`. It has no schemas, roles, or `\copy`. Turn on foreign keys in every connection with `pragma foreign_keys = on`, and use `.import --csv --skip 1` to load a CSV file. SQLite then stores `NA` and blanks as text, and `avg` counts them as zero. Run `update measures_staging set value = null where value in ('NA', '')` before you check or merge.
- **SQL Server Express:** it has no `on conflict`. Insert only rows with no match. Load files with the import wizard or `bulk insert`.
- **MongoDB and Firestore:** build the document ID from the seven key columns, so a repeat load cannot double a record. Check for a different value before you write.

Test the changed SQL on made-up data with the checks at the end of this file.

## Common mistakes

These are the mistakes AI tools and staff make most often when they load athlete data:

- Loading a CSV file straight into the measures table with no checks.
- Creating the measures table with an automatic row number as its only key. Every repeat import then doubles the data.
- Using `on conflict do nothing` alone. It drops a corrected value without telling anyone.
- Storing dates as text, or letting the database guess between day and month.
- Storing missing values as zero.
- Connecting a dashboard in live mode to a free plan, then running out of data transfer.
- Matching athletes on names.

## Example request

> I export a CSV from our force plate software every week. Load it into our Supabase database, and make sure I do not get duplicates when the dates overlap.

## Check the result

Run these checks with made-up data:

- Load a file, then load it again. Confirm the second load adds zero rows.
- Change one value in the file, and load it. Confirm the stored value did not change, the row is `held`, and `ams.held_tests` lists both values.
- Change only the `status` of one row, and load it. Confirm the row is `held`.
- Settle one conflict, and load the old file again. Confirm nothing changes.
- Put the same key in one file twice with two values. Confirm neither reaches `ams.measures`, and `ams.held_tests` lists both.
- Put an unknown athlete and a wrong unit in a file. Confirm the staging check counts each one.
- Rename a column in the file. Confirm the load stops.
- Pick one athlete and one date. Confirm the values match the original export, including the unit.

## Sources

These sources support the facts in this file. All were read on 2026-12-29:

- Supabase. Connect to your database. https://supabase.com/docs/guides/database/connecting-to-postgres. Direct connections use IPv6, the session pooler suits report tools, and the user name format for a custom role.
- Supabase. Connect to your database, SSL section. The same page as above. The default in many tools falls back to an unencrypted connection, and checking the server needs its certificate.
- Supabase. Import data. https://supabase.com/docs/guides/database/import-data. CSV import in the dashboard, with a 100 MB limit.
- Neon. Connect securely. https://neon.com/docs/connect/connect-securely. SSL is required, and `verify-full` is the strongest mode.
- Microsoft. PostgreSQL connector. https://learn.microsoft.com/en-us/power-query/connectors/postgresql. Power BI supports Import and DirectQuery for PostgreSQL, and may need the server's certificate for an encrypted connection.

The authors ran the PostgreSQL code in this file, and every check above except the last, on PostgreSQL 17 with made-up data on 2026-12-29. They did not run it on Supabase or Neon, and did not test the other notes for other databases. They tested the SQLite note about `NA` on SQLite 3.51. The table design and the conflict rule are practical guidance from the authors.
