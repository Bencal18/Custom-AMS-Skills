# Choose a free database

Last checked: 2026-12-29

Product names in this file are examples, checked on the date above. Naming a product is not an endorsement, and the list is not complete. Free plans change often. Confirm every limit on the vendor's own page.

## What it covers

This file compares eight widely used databases that have a free version. It covers what is free, the limit you reach first, and which one fits an athlete management system (AMS).

## Method

### Know the two kinds of free

Free means one of two things:

- **Free software:** you install it on a computer or server you control. There is no monthly fee, but someone must run updates, backups, and security.
- **Free hosted plan:** the vendor runs it for you, with limits on storage and use. The vendor can change the limits.

### Know the two kinds of database

Athlete data can go in either kind, but one fits better:

- **Relational:** data sits in tables with fixed columns, and you ask questions in SQL. This fits athlete, session, and measure tables, and report tools connect to it directly.
- **Document:** data sits in flexible records called documents. This fits apps with changing record shapes. Joins and squad summaries take more work.

### Compare the free software

These databases run on your own computer or server:

| Database | Kind | What is free | Main limit | Fits when |
|---|---|---|---|---|
| PostgreSQL | Relational | All of it, under an open source license | Someone must run the server | IT can host it, or you want to move between hosts later |
| MySQL Community | Relational | All of it, under the GPLv2 license | Someone must run the server | The organization already runs MySQL |
| SQLite | Relational | All of it, in the public domain | One writer at a time, and not safe for many computers over a shared folder | One analyst on one computer, or a prototype |
| SQL Server Express | Relational | The Express edition | 50 GB for each database and about 1.4 GB of memory for cached data, in the 2025 version | The organization uses Microsoft tools and has a Windows server |

### Compare the free hosted plans

These vendors run the database for you:

| Service | Kind | Free storage | Other free limits | What happens at the limit or when idle |
|---|---|---|---|---|
| Supabase | Relational, PostgreSQL | 500 MB for each project | 2 active projects, 5 GB of data out | The project pauses after 1 week without activity. Going over 500 MB breaks the plan's quota, and the database stops accepting writes when its 2 GB disk is 95% full. No automatic backups on the free plan |
| Neon | Relational, PostgreSQL | 1 GB for each project | 100 compute hours and 5 GB of data out for each project each month | It sleeps after 5 minutes idle. Writes that need more space fail at 1 GB. Past 5 GB of data out, the database stops until the next billing period. This file did not confirm what happens when compute hours run out |
| MongoDB Atlas | Document | 0.5 GB, indexes included | One free cluster for each project | The cluster pauses after 30 days with no connections. Free backups are only a private preview. This file did not confirm what happens at 0.5 GB |
| Firebase Cloud Firestore | Document | 1 GiB | 50,000 reads, 20,000 writes, and 20,000 deletes a day | Daily limits reset around midnight Pacific time. Going past them needs billing turned on, and so do backups and restores |

One Neon compute hour is one compute unit running for one hour. At the smallest size, a quarter unit, 100 compute hours last 400 hours.

Supabase adds sign-in, file storage, and a web API to the database. The web API is useful for an app, and it is also the main way data leaks. See [secure-and-back-up.md](secure-and-back-up.md).

### Choose one

Work down this list, and stop at the first line that fits:

1. The organization already runs a database server: use that one. IT already manages it.
2. One analyst, one computer, no sharing: use SQLite.
3. Your data will outgrow the free hosted plans within the time you need: use PostgreSQL on a server IT runs. If IT cannot run one, a free plan does not fit, so price a paid plan.
4. You are building an app with athlete sign-in: use Supabase.
5. You need a hosted database for reports only: use Neon or Supabase. With Supabase, plan for the pause during breaks and the off-season.

Choose MongoDB or Firestore only when an existing app already uses it, or a developer on staff has a clear reason. Firestore bills each document read, so a report that reads 60,000 measure documents passes the free daily reads in one refresh.

### Estimate whether the data fits

Estimate the rows first:

```text
rows per year = athletes × measures per session × sides × trials × sessions per year
```

Then multiply by the space each row uses:

```text
storage in MB = rows × bytes per row ÷ 1,000,000
```

In a test for this file, the measures table in [connect-and-load.md](connect-and-load.md) used about 212 bytes a row on PostgreSQL 17, with its index. At that size:

- 624,000 rows a year uses about 132 MB.
- 500 MB holds about three and a half years of data, and 1 GB holds about seven. Real tables also hold some empty space, so plan for less.

Your rows will differ. Load one month of data, measure the table, and scale up:

```sql
select pg_size_pretty(pg_total_relation_size('ams.measures'));
```

Store session summaries, not raw device samples. One GPS unit at 10 samples a second makes 36,000 rows an hour, which fills any free hosted plan quickly. Keep raw sample files in approved file storage.

## Common mistakes

These are the mistakes AI tools and staff make most often when they choose a free database:

- Quoting last year's free limits. Check the vendor's page.
- Putting real athlete data on a free plan before the organization approves it.
- Building on a free plan that pauses, then finding the dashboard down on the first day of preseason.
- Putting a SQLite file in a shared or synced folder for several people to edit. This can corrupt the file.
- Choosing a document database for tables that need joins.
- Assuming the vendor backs up a free plan.
- Creating the account with a personal email. Use an account the organization owns.

## Example request

> I have GPS and jump data for 60 athletes in spreadsheets. I know a bit of SQL and use Power BI. Which free database should I use?

## Check the result

Run these checks on the recommendation:

- Open the vendor's plan page. Confirm each limit you quoted.
- Recompute the storage estimate with the user's own numbers.
- Confirm the plan says what happens in an idle month.
- Confirm the report tool can connect to the database.
- Confirm the account belongs to the organization, with two admins.

## Sources

These sources support the figures in this file. All were read on 2026-12-29:

- Supabase. Pricing. https://supabase.com/pricing. Free plan: 500 MB database, 2 active projects, 5 GB egress, and a pause after 1 week of inactivity.
- Supabase. Database backups. https://supabase.com/docs/guides/platform/backups. Automatic daily backups cover paid plans. The page tells free plan users to export their data regularly.
- Supabase. Database size. https://supabase.com/docs/guides/platform/database-size. The free plan has a 2 GB disk, read-only mode starts at 95% of the disk, and the 500 MB quota does not trigger it.
- Neon. Plans. https://neon.com/docs/introduction/plans. Free plan: 1 GB of storage, 100 compute hours, and 5 GB of data transfer for each project, and a 5-minute idle limit that cannot be turned off.
- MongoDB. Free cluster limits. https://www.mongodb.com/docs/atlas/reference/free-shared-limitations/. 0.5 GB with indexes, one free cluster for each project, an automatic pause after 30 days with no connections, and backups in private preview.
- Google. Cloud Firestore quotas and limits. https://firebase.google.com/docs/firestore/quotas. Free daily quotas, and features that need billing.
- Microsoft. Editions and supported features of SQL Server 2025. https://learn.microsoft.com/en-us/sql/sql-server/editions-and-components-of-sql-server-2025. Express edition: free, 50 GB for each database, and 1,410 MB of buffer pool memory.
- PostgreSQL. License. https://www.postgresql.org/about/licence/. Free to use for any purpose.
- MySQL. License file. https://raw.githubusercontent.com/mysql/mysql-server/trunk/LICENSE. The Community release uses GPLv2.
- SQLite. Copyright. https://www.sqlite.org/copyright.html. The code is in the public domain.
- SQLite. Appropriate uses for SQLite. https://www.sqlite.org/whentouse.html. One writer at a time, and a warning about direct use from many computers over a network.

The order of choices is practical guidance from the authors of this repository. No study compares these databases for athlete monitoring.
