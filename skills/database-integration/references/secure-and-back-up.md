# Secure the database and back it up

Last checked: 2026-12-29

## What it covers

This file shows how to limit who can read athlete data, keep it off the public internet, handle keys, and back up a free database. The SQL is for PostgreSQL 15 or newer, which covers Supabase and Neon.

## Method

### Do this before real data goes in

Finish these steps while the database holds only made-up data:

1. Get approval from the organization's IT or compliance staff for the tool, the plan, and the region where the data sits.
2. Create the account under the organization, with two admins and multi-factor sign-in.
3. Create the roles and access rules below.
4. Test the access as each role.
5. Set up the backup.

### Create a read-only role for reports

Run this SQL as the database owner:

```sql
-- report-role
create role ams_report login;
grant usage on schema ams to ams_report;
grant select on ams.athletes, ams.measures, ams.measure_dictionary,
                ams.import_conflicts, ams.measures_report, ams.held_tests
  to ams_report;
```

The role cannot read `ams.athlete_names` or the staging table, and it cannot change anything. Set its password in `psql` with `\password ams_report`, so the password does not land in a script. Store it in a password manager.

### Turn on row rules

Row level security (RLS) makes the database check a rule for every row. With RLS on and no rule, a role sees no rows. Turn it on for every table, then add a rule for the report role:

```sql
-- row-rules
alter table ams.athletes            enable row level security;
alter table ams.athlete_names       enable row level security;
alter table ams.measure_dictionary  enable row level security;
alter table ams.measures            enable row level security;
alter table ams.measures_staging    enable row level security;
alter table ams.import_conflicts    enable row level security;

create policy report_reads_athletes on ams.athletes
  for select to ams_report using (true);
create policy report_reads_dictionary on ams.measure_dictionary
  for select to ams_report using (true);
create policy report_reads_measures on ams.measures
  for select to ams_report using (true);
create policy report_reads_conflicts on ams.import_conflicts
  for select to ams_report using (true);
```

To limit a report to one team, create a separate role with its own rules. Leave `ams_report` as it is:

```sql
-- team-role
create role ams_soccer login;
grant usage on schema ams to ams_soccer;
grant select on ams.athletes, ams.measures, ams.measure_dictionary,
                ams.import_conflicts, ams.measures_report, ams.held_tests
  to ams_soccer;

create policy soccer_reads_athletes on ams.athletes
  for select to ams_soccer using (team = 'womens_soccer');
create policy soccer_reads_dictionary on ams.measure_dictionary
  for select to ams_soccer using (true);
create policy soccer_reads_measures on ams.measures
  for select to ams_soccer using (exists (
    select 1 from ams.athletes a where a.athlete_id = measures.athlete_id));
create policy soccer_reads_conflicts on ams.import_conflicts
  for select to ams_soccer using (exists (
    select 1 from ams.athletes a where a.athlete_id = import_conflicts.athlete_id));
```

If a report connects but shows no rows, check for a missing rule first. Do not turn RLS off to fix it.

The table owner skips these rules. A view also skips them, unless you create it with `security_invoker = true`. Test access with the report role, not with the admin login.

### Keep the data off the public internet

Each kind of database has its own way to leak:

- **Supabase:** a web API exposes the `public` schema by default, and the publishable key is meant to be seen by anyone. A table in `public` with RLS off can be open to the internet. Keep athlete tables in the `ams` schema, do not add `ams` to **Exposed schemas**, and turn on RLS anyway. If an app needs the API, expose only what it needs, and write a rule for each table. Run the **Security Advisor** in the dashboard after every change.
- **Firestore:** security rules decide who can read. A rule that allows open access lets anyone who guesses the project ID read, change, or delete the data. Replace open rules before any real data goes in.
- **Neon and MongoDB Atlas:** anyone with the connection string can sign in. Protect it like a password. Limit access by network address where the plan allows it.
- **Your own server:** do not open the database port to the internet. Ask IT to put it behind the organization's network or VPN.
- **SQLite:** the file is the database. Anyone who can copy the file has all of it. Keep it in an encrypted, approved location.

### Handle keys and passwords

Follow these rules:

- Keep passwords, connection strings, and secret keys in a password manager or a secrets store the organization approves.
- Never put them in a spreadsheet, a script, a report file, or a chat with an AI tool.
- In Supabase, a secret key skips every row rule. Use it only on a server you control. The older `service_role` key does the same.
- Give each report and app its own role, so you can remove one without stopping the others.
- Run imports as the database owner, from one approved computer or server. Row rules block `\copy` for every other role. Keep that login out of reports and apps.
- Replace a password or key when a person who knew it leaves, or when it appears anywhere it should not.

### Back up a free database

Do not count on the vendor. On 2026-12-29, Supabase gave no automatic backups on its free plan, and Neon kept up to 6 hours of history. Export the database yourself with `pg_dump`, a free PostgreSQL tool:

```bash
pg_dump --format=custom --schema=ams --no-owner --file=ams-backup.dump "$AMS_ADMIN_URL"
```

`AMS_ADMIN_URL` is an environment variable that holds the admin connection string. Load it from the secrets store. Use the same version of `pg_dump` as the database, or a newer one.

Follow these rules for each backup:

- Schedule it after each import, and put the date in the file name.
- Store it in approved storage outside the database vendor. It holds the same athlete data, names included.
- Restore it to an empty test database once a season. A backup counts only after a restore works.

Create every role that your grants and rules name, such as `ams_report` and each team role, on the test server first, because `pg_dump` does not save roles. Then restore the file:

```bash
pg_restore --no-owner --exit-on-error --dbname="$AMS_TEST_URL" ams-backup.dump
```

For other databases, use the tool that comes with them: `mysqldump` for MySQL, `.backup` in the SQLite command line, `backup database` for SQL Server, and `mongodump` for MongoDB. Check that a Firestore plan allows exports before you rely on it.

## Common mistakes

These are the mistakes AI tools and staff make most often with database access:

- Creating athlete tables in the Supabase `public` schema with RLS off.
- Putting a Supabase secret key in a web page, an app, or a dashboard file.
- Turning RLS off because a report came back empty.
- Testing access with the admin login, which skips the rules.
- Connecting Power BI with the admin login.
- Checking only that RLS is on. A view, or a rule that lets everyone in, can still leak the data.
- Copying Firestore rules that allow open access, and never replacing them.
- Keeping the only backup inside the same vendor account.

## Example request

> I put our athlete data in Supabase last month. How do I check that nobody outside our staff can read it?

## Check the result

Run these checks:

- Sign in as `ams_report`. Confirm it can read `ams.measures_report`.
- As `ams_report`, try to read `ams.athlete_names`, and try to change a row in `ams.measures`. Confirm both fail.
- List the tables with RLS off. Confirm the query returns no rows:

```sql
-- list-open-tables
select schemaname, tablename
from pg_tables
where schemaname in ('ams', 'public') and not rowsecurity;
```

- List every table and view that the public roles can reach. `anon` and `authenticated` are the Supabase web API roles, and `everyone` means every login. Check that no row in the result holds athlete data:

```sql
-- list-public-grants
select n.nspname as schema_name, c.relname as object_name,
       case c.relkind when 'v' then 'view' when 'm' then 'materialized view'
                      else 'table' end as kind,
       coalesce(r.rolname, 'everyone') as who,
       string_agg(x.privilege_type, ', ') as can_do
from pg_class c
join pg_namespace n on n.oid = c.relnamespace
cross join lateral aclexplode(c.relacl) x
left join pg_roles r on r.oid = x.grantee
where n.nspname not in ('pg_catalog', 'information_schema')
  and c.relkind in ('r', 'p', 'v', 'm', 'f')
  and (x.grantee = 0 or r.rolname in ('anon', 'authenticated'))
group by 1, 2, 3, 4
order by 1, 2;
```

- List the rules that apply to those roles. Read each rule, and confirm it lets nobody see another person's data:

```sql
-- list-public-rules
select schemaname, tablename, policyname, roles, cmd, qual
from pg_policies
where roles && array['public', 'anon', 'authenticated']::name[];
```

- In Supabase, confirm `ams` is not in **Exposed schemas**, and run the **Security Advisor**. Then request a table through the web API with only the publishable key, from outside the organization's network. Confirm it returns no athlete data.
- Restore the latest backup to a test database. Confirm the row counts match.

These checks find the common leaks, not every leak. A function in an exposed schema can also return data. Ask IT or a developer to review the project before you call it private.

## Sources

These sources support the facts in this file. All were read on 2026-12-29:

- Supabase. Securing your API. https://supabase.com/docs/guides/api/securing-your-api. How grants and RLS control access through the web API.
- Supabase. Using custom schemas. https://supabase.com/docs/guides/api/using-custom-schemas. The `public` schema is exposed by default, and other schemas are not until you add them.
- Supabase. Row level security. https://supabase.com/docs/guides/database/postgres/row-level-security. Views skip RLS by default, and `security_invoker` changes that.
- Supabase. API keys. https://supabase.com/docs/guides/api/api-keys. Publishable keys are safe to show. Secret keys skip RLS.
- Supabase. Database backups. https://supabase.com/docs/guides/platform/backups. Automatic daily backups cover paid plans.
- Neon. Plans. https://neon.com/docs/introduction/plans. The free plan keeps up to 6 hours of history.
- Google. Fix insecure rules. https://firebase.google.com/docs/firestore/security/insecure-rules. The risk of open access rules.
- PostgreSQL. Row security policies. https://www.postgresql.org/docs/current/ddl-rowsecurity.html. With RLS on and no policy, no rows are visible. Table owners normally skip the rules.

The authors ran the PostgreSQL code in this file on PostgreSQL 17 with made-up data on 2026-12-29. They did not test it on a hosted service.
