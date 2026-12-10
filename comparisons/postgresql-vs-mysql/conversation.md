# PostgreSQL vs MySQL

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between PostgreSQL and MySQL. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we are starting a new SaaS product, and the team is split. Half used MySQL at their last job, half swear by Postgres. Is this just a religious war, or does the choice actually matter?

**Maya:** Both are mature, free, ACID relational databases, and both run most web workloads well. So it is not life or death. But they differ in how they store row versions, how far you can extend them, and their tooling for replication and sharding. Those differences show up in production, usually at the worst moment.

## Postgres writes a new version
<!-- show: diagram 1 -->
**Maya:** Start with an update in PostgreSQL. Updating row seven writes a complete new tuple, version two, into the heap. Version one stays there, marked with the transaction that ended it. Each index points at both versions.

**Arjun:** So the table just keeps growing?

**Maya:** Until autovacuum runs. When no snapshot needs version one anymore, its space is reused. Every transaction checks those markers against its snapshot, so readers never block writers. And if no indexed column changes and the page has room, a heap-only tuple update avoids touching the indexes at all.

**Arjun:** And if vacuum cannot keep up?

**Maya:** Tables and indexes bloat. Vacuum must also freeze old rows before the thirty-two bit transaction counter wraps. In the worst case the database stops assigning transaction IDs. So autovacuum tuning is part of running Postgres.

## MySQL updates in place
<!-- show: diagram 2 -->
**Maya:** InnoDB does the opposite. The table itself is a B plus tree ordered by primary key, and row seven is changed right where it sits in the clustered index leaf. Before that, InnoDB writes the old values to an undo log record, and the row gets a roll pointer to it.

**Arjun:** So a reader with an older snapshot follows that pointer?

**Maya:** Exactly, and rebuilds the version it should see. A purge thread deletes undo records once no snapshot needs them. One more detail: secondary indexes hold the primary key, so a lookup by a secondary index walks two trees.

**Arjun:** Which one suffers more from a long transaction?

**Maya:** Both, differently. In Postgres, dead tuples pile up in the table and its indexes. In InnoDB, the undo log grows and readers walk long version chains. Either way, monitor the oldest open transaction.

## Writes, keys and isolation
<!-- show: points -->
- Non-HOT Postgres updates touch every index
- InnoDB only updates indexes whose columns changed
- Random UUID keys hurt InnoDB's clustered layout
- Defaults differ: Read Committed versus Repeatable Read
**Arjun:** Our orders table will have eight indexes and constant status updates. Does that matter?

**Maya:** It does. A Postgres update that cannot be HOT writes a new entry in every index, even ones on unchanged columns. InnoDB only touches indexes whose columns changed. On the other hand, a Postgres index points straight at the heap. And with InnoDB's clustered layout, a random UUID version four key inserts all over the tree. Time-ordered keys help both, and PostgreSQL eighteen added a built-in UUID version seven function.

**Arjun:** And isolation? I assumed the defaults were the same.

**Maya:** They are not. Postgres defaults to Read Committed, and its Serializable uses snapshot isolation that aborts on anomalies without blocking. InnoDB defaults to Repeatable Read, where locking reads take gap locks on ranges. Code that is correct under one can misbehave under the other. Be explicit for things like seat booking.

## Where each one sits
<!-- show: diagram 3 -->
**Maya:** This chart puts feature breadth left to right and horizontal write scaling bottom to top. On their own, both are single-writer systems, so both sit low. Postgres sits further right because of its type system, index methods and extensions.

**Arjun:** And the ones up top are how you scale out?

**Maya:** Yes. Vitess shards MySQL behind a proxy that speaks the MySQL protocol. Citus distributes Postgres tables as an extension. CockroachDB reimplements a Postgres-compatible front end on a different storage design.

## Extensions, JSON and HA
<!-- show: points -->
- Postgres extensions: PostGIS, pgvector, Citus
- Partial indexes keep a Postgres index small
- jsonb with GIN indexes any key without declaring it
- MySQL has built-in automatic failover; Postgres needs Patroni or managed
**Arjun:** Where does Postgres really pull ahead?

**Maya:** Extensions. They add types, operators, index methods and languages. That is how PostGIS, pgvector and Citus exist. You also get GIN, GiST and BRIN indexes, and partial indexes, like an index only where status is pending. And jsonb with a GIN index answers queries over any key without declaring it in advance. In MySQL you usually expose a JSON field through a generated column to index it.

**Arjun:** And where does MySQL win?

**Maya:** Built-in high availability. Group Replication gives automatic primary election, and InnoDB Cluster bundles it with a router. Postgres streams its write-ahead log to standbys, but automatic failover needs a tool like Patroni or a managed service. Also, Postgres runs a process per connection, so you usually put a pooler in front.

## How to decide
<!-- show: diagram 4 -->
**Arjun:** So for our new product?

**Maya:** The chart starts with: does an existing platform, team or app already run one? If yes, keep what you run well. If not, do you need PostGIS, pgvector, GIN on jsonb or partial indexes? Then PostgreSQL.

**Arjun:** We might want vector search later. But say we did not.

**Maya:** Then: expect to outgrow one writer and shard? MySQL style means Vitess. Postgres style means Citus or distributed SQL. If no, are you very write-heavy, updating wide, heavily indexed rows? That leans MySQL. Otherwise, either works, and PostgreSQL is the common default.

## What to remember
<!-- show: points -->
- Postgres: new versions plus VACUUM; InnoDB: in place plus undo
- Postgres for types, indexes and extensions
- MySQL for simple primary-key OLTP and Vitess sharding
- Replicas are asynchronous by default in both
**Arjun:** Last myth. MySQL is not really ACID, right?

**Maya:** That was the old MyISAM engine. InnoDB is transactional and crash-safe. And another trap: replicas in both are asynchronous by default, so a read right after a write can miss it. Oh, and if you inherit MySQL eight point oh, it reached end of life in April twenty twenty-six, so plan the upgrade.

**Arjun:** So: Postgres by default, unless the team or the sharding plan says MySQL.

**Maya:** Both are safe choices. The patterns on the main page, like read replicas and the write-ahead log, show the mechanics in Go.
