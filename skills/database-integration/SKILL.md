---
name: database-integration
description: "Connect athlete data to a free database: Supabase, Neon, PostgreSQL, MySQL, SQLite, SQL Server Express, MongoDB, or Firebase. Load exports, pull from vendor APIs, link reports, and control access."
license: CC-BY-4.0. Scripts are MIT.
metadata:
  version: "1"
---

# Connect athlete data to a database

This skill helps you pick a database with a free version, load athlete data into it without doubled or lost rows, connect your reports, and control who can read it. To decide whether you need a database at all, use the `ams-architecture` skill if it is installed.

## When to use

Use this skill when the user asks to:

- Choose a free database for athlete data, or compare Supabase, Neon, PostgreSQL, MySQL, SQLite, SQL Server Express, MongoDB, and Firebase.
- Move athlete data from spreadsheets or CSV exports into a database.
- Pull results from a vendor's API on a schedule, with an alert when it fails.
- Move old Google Sheets data into a database.
- Connect a database to Power BI, Tableau, Python, R, or an app.
- Fix doubled rows, missing rows, or conflicting values after an import.
- Check that a database of athlete data is not open to the public.

This skill covers these topics:

| Topic | Reference file |
|---|---|
| The main free databases, their limits, and how to choose | [references/free-databases.md](references/free-databases.md) |
| Tables, CSV loading, repeat imports, conflicts, and report connections | [references/connect-and-load.md](references/connect-and-load.md) |
| Automatic import from a vendor's API, alerts, report refresh, and old Google Sheets data | [references/automatic-import.md](references/automatic-import.md) |
| Roles, row rules, keys, public access, and backups | [references/secure-and-back-up.md](references/secure-and-back-up.md) |

## Steps

When the user asks about one topic, load only that reference file. When the user asks to set up a database from the start, follow these steps in order:

1. Ask who will maintain the database, and whether that person writes SQL or code. If nobody does, say that a spreadsheet or low-code setup may fit better.
2. Ask whether real athlete data will go in, and whether the organization has approved the tool for it. Until it has, use made-up data only.
3. Ask for the sources, the number of athletes, the rows a year, and which report tool or app must connect.
4. Load [references/free-databases.md](references/free-databases.md).
5. Recommend one database. Give the reason, the limit the user will reach first, and what happens at that limit.
6. Tell the user to confirm the limits on the vendor's own page before they build.
7. Load [references/connect-and-load.md](references/connect-and-load.md).
8. Write the SQL to create the tables and the two views, `ams.held_tests` and `ams.measures_report`. Adapt it if the user's database is not PostgreSQL.
9. Load [references/secure-and-back-up.md](references/secure-and-back-up.md).
10. Set up the roles and access rules before any real data goes in.
11. Load one small file of made-up data, then load the same file again. Confirm the second load adds no rows.
12. Connect the report tool with the read-only role.
13. Set up a backup, and restore it once to a separate database.
14. When the user wants the data to arrive by itself, load [references/automatic-import.md](references/automatic-import.md). Do this only after a load by hand works.

## Core rules

Apply these rules to every database:

- Recommend PostgreSQL, hosted or on the organization's server, unless the user has a reason to choose another. The user can move it between hosts with little rework.
- Keep each original export file unchanged, outside the database. Rebuild from the files if a load goes wrong.
- Load every file into a staging table first. Check it there, then move it to the measures table.
- Put a unique key on the measures table, so the database refuses doubled rows.
- Never overwrite a value that conflicts with a new one. Hold both, and ask a person.
- Connect reports with a read-only role. Never use the admin login in a report or an app.
- Keep athlete names in a separate table that the report role cannot read.

## Checks before answering

Run these checks on your own answer before you show it:

- Confirm the size estimate, with the user's own row count, fits the plan's storage limit for the time the user needs.
- Confirm you gave the date the limits were checked, and told the user to check them again.
- Confirm no password, key, or connection string with a password appears in your reply, a script, or a report file.
- Confirm the row counts add up: rows in the file equal rows added, plus rows already stored, plus rows held.
- Confirm the SQL matches the user's database. SQL for PostgreSQL does not always run on MySQL, SQLite, or SQL Server.
- Say which steps you ran, and which steps the user still has to run.

If a check fails, say which check failed and why. Do not hide the result.

## Limits

Follow these limits:

- Frame every result as decision support. Do not make clearance, return-to-sport, injury-risk, or training decisions. Leave those to the practitioner.
- Do not say that a database or plan complies with FERPA, HIPAA, GDPR, or any other law. Tell the user to ask their compliance, legal, or IT staff.
- Do not treat a free plan as approved for athlete data. Free plans often lack the contract terms an organization needs.
- Do not quote plan limits from memory. Use the reference file with its date, or the vendor's own page.
- Do not ask for passwords, keys, or webhook addresses. If the user pastes one, do not repeat it. Tell them to replace it.
- Before you run SQL that deletes, drops, or overwrites anything, show it and get the user's approval. Confirm a backup exists.
- If any athletes are minors, remind the user to check the consent rules and the rules on parent or guardian access.

## References

Load these files when needed:

- [references/free-databases.md](references/free-databases.md): eight databases with a free version, their limits, and how to choose.
- [references/connect-and-load.md](references/connect-and-load.md): tables, loading, conflicts, and connections.
- [references/automatic-import.md](references/automatic-import.md): a script that pulls from a vendor's API, loads, logs, and alerts, and a one-time move from Google Sheets.
- [references/secure-and-back-up.md](references/secure-and-back-up.md): roles, row rules, keys, public access, and backups.

The `ams-data-setup` skill explains the table layout in full. The `ams-architecture` skill covers the whole system. Do not rely on either being installed.
