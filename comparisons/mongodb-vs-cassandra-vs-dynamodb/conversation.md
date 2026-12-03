# MongoDB vs Cassandra vs DynamoDB

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between MongoDB, Cassandra and DynamoDB. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our activity feed table has outgrown a single Postgres node. The proposals on my desk say MongoDB, Cassandra and DynamoDB. They are all NoSQL. Does it matter which?

**Maya:** It matters a lot. All three spread data across machines by a key you choose, and all three reward you for designing around your access patterns. They differ in how much querying they give you and who runs them. MongoDB is the most general, Cassandra is built for heavy writes across datacenters, and DynamoDB is fully managed with predictable latency, as long as every query goes through a key.

## MongoDB: routers and replica sets
<!-- show: diagram 1 -->
**Maya:** In a sharded MongoDB cluster, the app talks to a router called mongos. The router looks up the config servers, which know which shard owns which range. If the query includes the shard key, it goes to one shard. If not, it asks every shard.

**Arjun:** So a query without the shard key still works, it is just slower?

**Maya:** Right. MongoDB forgives the most. Each shard is a replica set with an elected primary that takes all writes for its ranges, and secondaries copy it. With write concern majority, the default in most topologies, a write is acknowledged once a majority of voting members have it, so it survives a primary failover.

## Cassandra: a leaderless ring
<!-- show: diagram 2 -->
**Maya:** Cassandra has no primary. Any node can coordinate a request. It hashes the partition key to find the replicas on the token ring and always sends the write to all three. The consistency level says how many acknowledgements to wait for. With quorum, that is two of three.

**Arjun:** People tell me Cassandra is eventually consistent. Is it?

**Maya:** It is as consistent as you ask. Quorum writes plus quorum reads overlap, because writes plus reads is greater than the replication factor, so a read sees the latest acknowledged write. Level one is fastest and may be stale. Conflicts are resolved per column by timestamp, last write wins, so clocks matter. And regular anti-entropy repair is what actually guarantees replicas converge.

## DynamoDB: managed partitions
<!-- show: diagram 3 -->
**Maya:** In DynamoDB, a request router hashes the partition key and finds the partition. Each partition is a replication group across three availability zones, with a leader elected by Multi-Paxos. The leader takes writes and serves strongly consistent reads.

**Arjun:** And eventually consistent reads go to any replica?

**Maya:** Yes, which is why they cost half as much. They are the default; you ask for strong reads explicitly, and you cannot get them on global secondary indexes. Each partition serves up to three thousand read units and one thousand write units per second, and DynamoDB splits busy or large partitions for you.

## Choosing the partition key
<!-- show: points -->
- High cardinality and even traffic, never a status flag or date alone
- DynamoDB: one hot key throttles while the table looks idle
- Cassandra: time-bucket partitions so they stop growing
- MongoDB: avoid increasing ranged keys like timestamps
**Arjun:** If DynamoDB splits partitions automatically, why worry about the key?

**Maya:** Because one hot key can only use one partition. A bad key throttles regardless of table capacity. In Cassandra, a partition that grows forever, like all events for a busy tenant, gets slow to read, compact and repair, so bucket it by tenant and day. In MongoDB, a ranged key on a timestamp sends every insert to the last chunk.

**Arjun:** And if I pick wrong?

**Maya:** MongoDB can reshard a collection, if you have spare disk and I O while it copies. The other two cannot change the key. In Cassandra, a new query usually means a new table written in parallel.

## Multi-region and transactions
<!-- show: points -->
- Cassandra: every datacenter writes, local quorum keeps latency local
- MongoDB: one primary per shard, so writes travel to it
- DynamoDB global tables: eventual or strong, chosen at creation
- Last writer wins can silently drop concurrent updates
**Arjun:** We want users in Europe and India to write locally. Who handles that?

**Maya:** Cassandra was designed for it. Each datacenter has its own replication factor, every one accepts writes, and local quorum keeps latency local. MongoDB keeps one primary per shard, though zone sharding can pin a region's data to shards whose primaries live there. DynamoDB global tables are either eventual, last writer wins, or strong, which needs exactly three regions and does not support transactions.

**Arjun:** And transactions in general?

**Maya:** MongoDB has multi-document ACID transactions, even across shards, at a cost. DynamoDB covers up to one hundred items in one region at twice the capacity. Cassandra has lightweight transactions on one partition. Often a conditional write on a version attribute is cheaper.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart separates two decisions. Left to right is query flexibility, bottom to top is how much you run yourself. Self-run MongoDB is top right, Cassandra top left. DynamoDB is bottom left: narrow and hands off.

**Arjun:** And Atlas and Keyspaces sit lower than their self-run versions.

**Maya:** Exactly. Running it yourself and how much it can query are separate choices. Both MongoDB and Cassandra move down through managed offerings without changing the data model. DynamoDB has no self-run version for production, and its narrow query model is what makes its latency predictable.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** Walk me through it for the feed.

**Maya:** First: do you still need joins and multi-row SQL transactions? If yes, none of these. Use distributed SQL or shard the relational database. If no, are access patterns known and all keyed? If you need ad hoc queries, MongoDB.

**Arjun:** Our feed is keyed by user and time. That is all.

**Maya:** Then next: all-in on AWS and want no servers? DynamoDB. If not, a very high write rate or active-active datacenters points to Cassandra. Otherwise, MongoDB again. A feed with heavy writes across our own regions sounds like Cassandra, if we have people to run it.

## What to remember
<!-- show: points -->
- List the queries first, design the keys second
- MongoDB for flexible queries, Cassandra for writes, DynamoDB for hands off
- One hot partition key throttles any of them
- Consistency is a setting you choose per request
**Arjun:** One worry. Doesn't MongoDB lose data?

**Maya:** That reputation came from old defaults. Since five point oh the default write concern is majority in most deployments. And if the data fits on one primary plus replicas for the foreseeable future, Postgres with joins and simple transactions may still be the best answer.

**Arjun:** Queries first, key second, and check who will be on call.

**Maya:** That is it. The patterns on the main page, like sharding, consistent hashing and quorum, show the mechanics in Go.
