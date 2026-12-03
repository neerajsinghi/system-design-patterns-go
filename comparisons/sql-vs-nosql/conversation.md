# SQL vs NoSQL

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between relational databases and the NoSQL families. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, I am designing the data layer for a new marketplace. A friend told me SQL does not scale and we should go NoSQL from day one. Is that still true in twenty twenty-six?

**Maya:** It was never quite true. SQL versus NoSQL is less a choice between two products than a choice of data model, and of where the work happens. A relational database lets you store data once and ask questions you did not plan for. NoSQL families ask you to shape data around queries you already know, and in return make it easier to spread across machines. For most new systems, relational is the right default.

## Relational: plan at query time
<!-- show: diagram 1 -->
**Maya:** Here a SQL query goes to the planner. The planner picks an index on orders dot user id and an index on users dot id, joins them, and the transaction sees one consistent snapshot.

**Arjun:** So the planner decides how to combine tables, not me.

**Maya:** Right, at query time. Data is normalised into tables, so an update touches one row. And because every table shares one transaction log, a transaction can change many rows atomically. The cost: it is designed around one writer node. Spreading it out is something you add later.

## Document: store it the way you read it
<!-- show: diagram 2 -->
**Maya:** A document store keeps data read together as one document. Here a router uses user id as the shard key to pick shard A or B. Shard A holds one document: the user, their addresses and their cart.

**Arjun:** So reading a user's page is one lookup, no join.

**Maya:** Exactly. A single-document write is atomic. MongoDB has multi-document transactions too, but its own docs say they cost more and are no substitute for good schema design. Embed children when they are bounded and read with the parent. Reference them when they are unbounded, because a MongoDB document caps at sixteen megabytes.

## Key-value: one hop by key
<!-- show: diagram 3 -->
**Maya:** A key-value store only knows keys. A hash of the key picks node one, two or three, and you get back value bytes. Every operation is one hop to one place, and scaling out means adding nodes.

**Arjun:** And if I need to find users by email instead of ID?

**Maya:** That is your job. Secondary lookups become extra keys you maintain yourself. Sessions, caches and counters fit beautifully. A system of record with many query directions does not.

## Wide-column: sorted partitions
<!-- show: diagram 4 -->
**Maya:** In a wide-column store, a write is routed by partition key, here device id, to one partition on its replicas. Inside that partition, rows are sorted by a clustering key: ten o'clock, ten oh one, ten oh two.

**Arjun:** So the last hour for one device is a single scan.

**Maya:** One sequential scan of one partition. Cassandra and ScyllaDB write to a log-structured merge tree, so writes are cheap appends. The catch is that you design one table per query, so the same data is often written to several tables.

**Arjun:** And a busy device just keeps growing its partition?

**Maya:** That is the trap. A partition key that is skewed or grows without bound concentrates load on one partition, no matter how many nodes you add. Bucket by time, like device and day, so each partition stays a sane size.

## Graph: relationships are edges
<!-- show: diagram 5 -->
**Maya:** In a graph database, relationships are stored as edges. Alice follows Bob, Bob follows Chen, and both Alice and Chen bought product seven.

**Arjun:** Couldn't I do friends of friends with recursive SQL?

**Maya:** For one or two hops, SQL is often fine. But each hop is an index lookup and intermediate rows can explode. A graph traversal follows stored edges, so cost grows with the neighbourhood you touch, not the total size. The downside is that graphs are hard to partition, because traversals cross machines. Most graph databases scale up and add replicas.

## Where each one sits
<!-- show: diagram 6 -->
**Maya:** This chart puts query flexibility left to right and native scale-out bottom to top. You can see the classic trade as a diagonal. Postgres and MySQL sit bottom right, flexible but scale up. Cassandra and DynamoDB sit top left: they scale by key, with narrow queries.

**Arjun:** And Spanner and CockroachDB top right. Have they solved it?

**Maya:** They pay for it with cross-node coordination on every write, which shows up as latency. MongoDB sits in the middle: richer queries than a key store and built-in sharding, but queries that miss the shard key fan out to every shard. And remember, the lines have blurred. Postgres has jsonb with GIN indexes, and DynamoDB has transactions.

## How to decide
<!-- show: diagram 7 -->
**Arjun:** Walk me through the marketplace.

**Maya:** First: does it fit on one primary node for the next few years? Almost certainly yes. Then, is it mostly relationship traversal, many hops deep? No. So relational: Postgres or MySQL.

**Arjun:** And if we outgrow one node?

**Maya:** Then: need SQL and multi-row transactions across nodes? NewSQL, like Spanner, CockroachDB or TiDB. If not, are access patterns known and keyed? If not, a document store. If yes, time-ordered rows per key at a high write rate means wide-column. Otherwise, key-value, like DynamoDB. But even then, you would usually move only the pattern that outgrew the primary, fed by change data capture.

## What to remember
<!-- show: points -->
- Relational is the right default for a system of record
- NoSQL means shaping data around known queries to scale by key
- NoSQL still has a schema; it lives in your code
- A skewed partition key limits scale however many nodes you add
**Arjun:** So NoSQL is not faster and does not mean no schema?

**Maya:** A key lookup is fast in any database with an index. NoSQL is easier to scale out for keyed access, which is different from speed on one machine. And the schema still exists, in your code and in every document already written. Changing it means migrating or handling old shapes forever.

**Arjun:** Postgres for the system of record, specialised stores for specific read paths.

**Maya:** That is the shape most systems end up with. The patterns on the main page, like sharding, consistent hashing and the LSM tree, show each piece in Go.
