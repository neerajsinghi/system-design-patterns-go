# Strong vs Eventual Consistency

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between strong and eventual consistency, and the models in between. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we moved product reads to replicas last month. Now support tickets say: I changed my shop name and the page still shows the old one. The team wants to make every read strongly consistent. Is that the fix?

**Maya:** It would fix that ticket and cost you everywhere else. Strong consistency, in the precise sense, linearizability, means the system behaves as if there were one copy: once a write is acknowledged, every later read sees it. Eventual consistency only promises replicas converge if writes stop. And in between there are cheap guarantees, like read-your-writes, that fix exactly what your users noticed.

## How strong consistency works
<!-- show: diagram 1 -->
**Maya:** Follow the sequence. A client writes x equals two to the leader. The leader appends it to follower one and follower two. Follower one says ok, and now two of three replicas have it, a majority. Only then does the leader acknowledge the commit.

**Arjun:** And the read goes to the leader?

**Maya:** To the leader, which must confirm it is still leader, or to a quorum that overlaps every write quorum. Either way, the read sees two. The catch: if the leader is cut off from the majority, it can no longer commit or serve linearizable reads. The majority side elects a new leader, and the minority side has to refuse.

## How eventual consistency works
<!-- show: diagram 2 -->
**Maya:** Now the relaxed version. Client A writes x equals two to replica one, which acknowledges immediately. Client B reads x from replica two and gets one. Stale. Later, replica one sends the change to replica two, and B's next read returns two.

**Arjun:** And if two replicas accept conflicting writes at the same time?

**Maya:** Then a rule decides. Last writer wins by timestamp, or a merge such as a CRDT. Last writer wins can silently drop one of the two updates. Notice that eventual consistency is about visibility, not durability. Data loss comes from acknowledging before a write is durable, or from that silent overwrite.

## The middle ground
<!-- show: diagram 3 -->
**Maya:** Here is the fix for your ticket. The client writes x equals two to the primary, and gets back a token, position one hundred and five. Then it reads from a replica, but says: answer only once you have applied at least one hundred and five. The replica waits, then returns two.

**Arjun:** So the user sees their own change, but other users might still see the old name for a moment.

**Maya:** Exactly. That is read-your-writes. If the replica is too far behind, route the read to the primary instead. MongoDB causal sessions and Cosmos DB session tokens both work this way.

**Arjun:** Simpler still: could we just send that user's reads to the primary for a little while after they write?

**Maya:** Yes, that is the other common version. Route their reads to the primary for a short window after a write, then go back to replicas. Everyone else keeps reading from replicas, so the primary only carries the people who just changed something.

## Session and causal guarantees
<!-- show: points -->
- Read-your-writes: you see your own changes
- Monotonic reads: you never see a value go backwards
- Causal: no one sees a reply without its post
- These survive partitions if a client sticks to its replicas
**Arjun:** Are there other cheap guarantees like that?

**Maya:** Monotonic reads: once you have seen a value, you never see an older one. That stops comments appearing and disappearing as requests hit different replicas. Causal consistency extends this to everyone: if a reply was written after reading a post, nobody sees the reply without the post. Jepsen calls these sticky available. They keep working during a partition as long as each client talks to the same replicas.

## What CAP really says
<!-- show: points -->
- CAP applies only during a partition
- You cannot give up partition tolerance, so CA is not real
- PACELC: else, choose latency or consistency
- Describe each operation, not the product, with a letter pair
**Arjun:** Isn't this just CAP? Pick two of three?

**Maya:** That framing misleads. CAP uses narrow definitions: consistency means linearizability, and availability means every non-failing node answers. It says that during a partition, a node that cannot reach the others must either refuse or answer from what it has. It says nothing about healthy networks or latency.

**Arjun:** So is Postgres CP or AP?

**Maya:** Neither, really. Clients cut off from the primary cannot write, and replica reads are not linearizable. PACELC is more useful: otherwise, in normal operation, choose latency or consistency. That trade happens on every single request.

## Where each one sits
<!-- show: diagram 4 -->
**Maya:** This chart puts read guarantee left to right and coordination cost per write bottom to top. Each point is a database in a particular setting, because the same product moves depending on configuration. Cassandra at one sits bottom left. Cassandra at local quorum moves right.

**Arjun:** And Spanner and Cosmos Strong are top right.

**Maya:** Strong across regions costs at least one inter-region round trip per write. Cosmos DB's docs put multi-region strong writes at about twice the round trip between the two farthest regions. That is why many systems pick the bottom right: strong within one region, where a quorum is cheap, and asynchronous across regions.

## How to decide
<!-- show: diagram 5 -->
**Arjun:** Walk me through it for our shop.

**Maya:** First: can a stale read break an invariant, like a balance, stock or uniqueness? For checkout stock, yes. Writers in several regions? If not, strong in one region: the Postgres primary, DynamoDB consistent read, or Cassandra quorum.

**Arjun:** And the shop name page?

**Maya:** No invariant breaks. So, must users see their own changes straight away? Yes. Must related changes appear in order to everyone? Not really. That lands on session guarantees, read-your-writes routing. If nobody needs their own changes immediately, like view counts, plain eventual is fine.

## What to remember
<!-- show: points -->
- Strong: one-copy behaviour, paid for in coordination
- Eventual: fast and always available, possibly stale
- Session guarantees fix what users notice, cheaply
- Use conditional writes when two clients may act on stale data
**Arjun:** One more. Quorum reads and writes make Cassandra linearizable, right?

**Maya:** Not quite. Overlapping quorums make reads see acknowledged writes, but last-writer-wins timestamps and failed partial writes can still produce surprising orders. For compare-and-set, use lightweight transactions. Eventual consistency becomes dangerous when two clients read the same stale value and both act on it, like overselling the last ticket.

**Arjun:** Strong where invariants live, sessions for users, eventual for the rest.

**Maya:** That is it. The patterns on the main page, like quorum, read replicas and vector clocks, show each piece in Go.
