# Read Replicas

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the read replicas pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The primary is drowning in reads
<!-- show: title -->
**Arjun:** Maya, our primary database is pegged at full CPU, and it's almost all reads. We read roughly a hundred times more than we write. Someone suggested sharding, but the whole dataset fits comfortably on one machine.

**Maya:** Then sharding is overkill. Your problem isn't data size, it's read capacity. The usual answer is read replicas: one leader accepts every write, and several followers copy the leader's replication log and serve reads.

**Arjun:** That sounds almost too easy. What's the catch?

**Maya:** The copying is asynchronous. A follower might be milliseconds behind, or minutes under load. That's replication lag, and every interesting problem in this pattern comes from it.

## Read your own writes
<!-- show: diagram 1 -->
**Maya:** Here's the most visible symptom and the fix. The client writes name equals Grace to the leader, and gets back version forty-two, its position in the log. The leader replicates to replica one, lagging fifty milliseconds, and replica two, lagging five hundred.

**Arjun:** And the read goes to replica one, saying it needs at least version forty-two.

**Maya:** Right. If that replica has applied forty-two or more, it answers Grace. If no replica has caught up yet, the client falls back to the leader, which always has it. That's read-your-writes consistency: remember the version of your last write, and only read from a node that has reached it.

**Arjun:** Without that, the user saves, refreshes, sees the old name, and thinks the save failed.

**Maya:** Exactly. It's the bug report everyone gets first.

## What the Go demo does
<!-- show: points -->
- Leader plus two followers lagging fifty and five hundred milliseconds
- Plain reads: Ada sees her old name after renaming
- Session reads: leader once, then replica one
- Nine reads on followers, one on the leader
**Maya:** The example builds a Cluster with one leader and two followers. Followers apply log entries in order, so they always hold a consistent prefix of the log. First, Ada renames herself to Grace using plain Read, and both replicas still say Ada.

**Arjun:** Then with a Session?

**Maya:** The Session remembers its last write version and uses Read At Least for every read. Right after the write, no replica has it, so the leader answers. Sixty milliseconds later, replica one has caught up and serves the next three reads, while the slow replica is skipped. Overall, nine reads went to followers and only one to the leader.

**Arjun:** And Bob, who never wrote anything?

**Maya:** He can still see the old name from replica two. These are session guarantees. They only protect whoever carries the session.

## Stateless servers and signed tokens
<!-- show: points -->
- The next request may land on a different app server
- Session state fits in a small signed token
- Any server can resume the session from the cookie
- Forged high versions would pin every read to the leader
**Arjun:** Our app servers are stateless behind a load balancer. The session lives in one server's memory, so the next request loses it.

**Maya:** That's the first real-world extension. The session state is tiny: last write version, highest version read, and the time of the last write. The demo packs it into twenty-five bytes, adds an HMAC signature, and encodes it as a seventy-six character cookie. Any server can call Resume Session and continue.

**Arjun:** Why sign it? It's just a number.

**Maya:** A forged low version only hurts the client. A forged high version can never be satisfied by a replica, so it pins every read to the leader. The demo shows an edited cookie rejected for a bad signature.

## Monotonic reads
<!-- show: points -->
- Refreshing can hit a fresh replica, then a stale one
- Remember the highest version read
- Only read from replicas at least that far along
**Arjun:** What about a user who never writes, like someone watching a live score page?

**Maya:** They can see time run backwards. One refresh hits the fresh replica, the next hits the stale one. In the demo, a plain session polling four times goes back in time twice.

**Arjun:** So remember what they've read, not just what they wrote.

**Maya:** Exactly. With the monotonic reads option, the session records the highest version it has read, and skips replicas behind that. The same poll goes back in time zero times. Combine read-your-writes and monotonic reads on one session, with a single leader ordering writes, and you get causal consistency within that session.

## The shortcut that breaks
<!-- show: points -->
- Leader for a fixed window after each write
- No version plumbing needed
- Loads the leader even when replicas have caught up
- Breaks silently when lag exceeds the window
**Arjun:** Isn't there a simpler trick? Just send a user's reads to the leader for a while after they write.

**Maya:** There is, and Rails does a time-based version of it. No versions needed. But the demo compares them. One write, then a read every fifty milliseconds. The version token sends one read to the leader and serves none stale. A two hundred millisecond leader window sends four reads to the leader, and once the window expires, the five hundred millisecond replica serves three stale reads.

**Arjun:** So the window is both more expensive and less correct.

**Maya:** When lag exceeds the window, yes, and lag has no bound under load.

## Limits and failover
<!-- show: points -->
- Writes still go to one leader
- Async failover can lose writes
- Versions need an epoch to survive a failover
- Linearizable reads need the leader or quorum reads
**Arjun:** Where does this pattern stop helping?

**Maya:** Writes don't scale, because the leader is still one node. If writes are the bottleneck, look at sharding. With async replication, a failover can lose writes the new leader never received. And versions are positions in one leader's log, so real systems carry an epoch or term too, like a Postgres timeline or a MySQL GTID's server ID.

**Arjun:** And if every read has to be the latest?

**Maya:** Then read from the leader, use synchronous replication, or quorum reads. Replicas are for workloads that tolerate slightly stale data: feeds, catalogues, dashboards.

**Arjun:** Do real databases give me the version to track?

**Maya:** They do. In Postgres, you read the current write-ahead log position on the primary after a write, and only use a standby whose replay position has reached it. MySQL does the same with GTID sets. MongoDB's causally consistent sessions and Cosmos DB's session tokens do the whole thing for you, including passing the token between clients.

## What to remember
<!-- show: points -->
- Leader takes writes, followers serve reads
- Lag is real and unbounded under load
- Track versions for read-your-writes and monotonic reads
- Carry session state in a signed token
**Arjun:** Let me sum up. Replicas scale reads, not writes. Lag is the enemy. I track the version of my last write and my last read, and only use replicas that have caught up. And I carry that in a signed token so any server can honour it.

**Maya:** That's it. Cache-aside and CQRS, linked on the main page, are the other ways to scale reads.
