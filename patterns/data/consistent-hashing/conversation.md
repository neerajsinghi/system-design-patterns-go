# Consistent Hashing

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the consistent hashing pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One more cache node
<!-- show: title -->
**Arjun:** Maya, we added a fifth node to our cache cluster to handle more traffic, and the hit rate collapsed. The database nearly fell over. We added capacity and got an outage. What happened?

**Maya:** Let me guess: you pick a node with the hash of the key, modulo the number of nodes.

**Arjun:** Yes. It's simple and it spreads keys evenly.

**Maya:** It does, until N changes. Going from four to five nodes changes the owner of about eighty per cent of keys. For a cache, that's a near-total miss storm. For a datastore, it means moving most of your data. Consistent hashing fixes exactly that.

## Why modulo reshuffles everything
<!-- show: points -->
- hash modulo N ties every key's owner to the value of N
- 4 to 5 nodes: about 80 per cent of keys change owner
- Consistent hashing: only about 1 in N keys move
**Arjun:** Why eighty per cent? I only added one node.

**Maya:** Because every key's owner depends on N itself. When N goes from four to five, a key stays put only if its hash gives the same remainder modulo four and modulo five. That's true for only about one key in five. The other four in five land somewhere new, even though four of your five nodes didn't change at all.

**Arjun:** And with consistent hashing?

**Maya:** Only about one in N keys move. For four to five nodes, that's about twenty per cent, and every one of them moves to the new node, which is the only place they should go.

## The ring
<!-- show: diagram 1 -->
**Maya:** Here's how. Picture a ring of two to the sixty four positions. You hash both nodes and keys onto that same ring. A key belongs to the first node clockwise from its hash. In the diagram, each node appears more than once, A zero, B zero, C zero, A one, and so on. Those are virtual nodes.

**Arjun:** And D zero is the new node.

**Maya:** Right. Look at key x. Its hash lands between A one and D zero, so going clockwise it now hits D. Before D joined, the next node after A one was B one, so key x belonged to B. As the note says, only keys in that arc, from A one up to D zero, move, and they move from B to D.

**Arjun:** Everything else on the ring stays put.

**Maya:** Exactly. When a node joins, it takes over only the arcs just before its positions. When a node leaves, its arcs pass to its clockwise neighbours.

## Virtual nodes
<!-- show: points -->
- 1 position per node: shares between 6 and 43 per cent
- 10 vnodes: 13 to 25 per cent
- 100 vnodes: 18 to 23 per cent; 1,000 vnodes: 19 to 21 per cent
- Bigger nodes can get more vnodes
**Arjun:** Why put each node on the ring many times?

**Maya:** Because a single position per node gives very uneven arcs. The example measures it with five nodes, where the ideal is twenty per cent each. With one position per node, shares range from about six per cent to about forty three. With ten virtual nodes, thirteen to twenty five. With one hundred, roughly eighteen to twenty three. With one thousand, nineteen to twenty one.

**Arjun:** So why not a million?

**Maya:** The ring gets bigger, and each lookup is a binary search over all positions, so it costs log of nodes times vnodes instead of constant time. The upside is flexible: give bigger machines more vnodes, and they take a proportionally bigger share.

## What the Go demo does
<!-- show: points -->
- Add hashes node, hash, 0 through vnodes minus 1 into a sorted slice
- FNV-1a plus a splitmix finaliser spreads similar names
- Get binary-searches and wraps around past the end
- GetN walks on to collect distinct physical nodes for replicas
**Arjun:** How does the repo build the ring?

**Maya:** New takes the vnode count and creates a Ring. Add hashes the node name plus a hash sign and an index, for every vnode, and inserts each position into a sorted slice, with a map from position to owner. Get binary-searches for the first position at or after the key's hash, and wraps to the start past the end.

**Arjun:** Any subtle bits?

**Maya:** The hash. Raw FNV of near-identical strings like node one and node two clusters on the ring. So the code runs a splitmix finaliser after FNV, which spreads them uniformly. And GetN keeps walking clockwise, collecting distinct physical nodes. That's how Dynamo-style systems choose replica sets: the owner plus the next distinct nodes.

**Arjun:** And the numbers?

**Maya:** Growing from four to five nodes with one hundred thousand keys, modulo moves eighty per cent. The ring moves about nineteen and a half per cent, against an ideal of twenty, and all of them go to the new node.

## The catches
<!-- show: points -->
- Load is only statistically even; hot keys still create hotspots
- Every client must agree on membership
- Range scans are impossible: adjacent keys scatter
**Arjun:** What doesn't it solve?

**Maya:** Load is only statistically even, and it needs many vnodes to get there. A single hot key still lands on one node, so hot keys still create hotspots. And there's no central mapping table, which is great, because every client computes the same placement. But only if they agree on membership.

**Arjun:** What if two clients have different node lists?

**Maya:** Then they disagree on owners, and you get misses or split data. Membership has to come from gossip, a coordinator, or service discovery. And range scans are impossible, because adjacent keys scatter all over the ring.

## When not to use it
<!-- show: points -->
- Good: distributed caches, partitioned key-value stores, sticky balancing
- Bad: static membership, where plain modulo is simpler
- Bad: range queries, which need range sharding
- Tiny exact mapping: consider jump hash or rendezvous hashing
**Arjun:** So should every sharded system use a ring?

**Maya:** No. If membership never changes, plain modulo is simpler. If you need range queries, use range sharding. And if you want a tiny exact mapping with no memory overhead, look at jump consistent hash or rendezvous hashing.

**Arjun:** But for caches where nodes come and go?

**Maya:** That's the sweet spot. Dynamo, Cassandra and Riak use a ring with virtual nodes. Ketama-based memcached clients use it, and so do nginx and HAProxy for upstream selection.

## What to remember
<!-- show: points -->
- Modulo N reshuffles most keys whenever N changes
- On a ring, a key belongs to the first node clockwise
- Adding a node moves about 1 in N keys, all to the new node
- Use many virtual nodes, and agree on membership
**Arjun:** Let me summarise. Put nodes and keys on the same ring, each key goes to the next node clockwise, and a new node only steals the arcs right before its positions.

**Maya:** Yes. Use plenty of virtual nodes for even load, and make sure every client sees the same membership.

**Arjun:** So our fifth node should have moved twenty per cent of the cache, not eighty.

**Maya:** Exactly. Same capacity gain, without the miss storm.
