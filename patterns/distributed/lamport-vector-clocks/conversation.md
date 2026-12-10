# Lamport Clocks and Vector Clocks

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the Lamport and vector clocks pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Which write came first?
<!-- show: title -->
**Arjun:** Maya, we have a profile store replicated in two regions, and both accept writes. When two updates to the same profile meet, we keep the one with the later timestamp. But last week a user's change vanished, and the timestamps looked backwards. Aren't server clocks good enough?

**Maya:** Not for this. Physical clocks drift and jump. NTP corrections, leap seconds, VM pauses. So wall clock timestamps can't reliably tell you which of two events on different machines came first, or whether one could have caused the other. And replicas need exactly that, both to order updates and to detect real conflicts.

**Arjun:** So what do we use instead?

**Maya:** Logical clocks. They don't measure time at all. They count events, and they travel with messages. There are two classic ones: Lamport clocks and vector clocks.

## The Lamport clock
<!-- show: points -->
- Local event or send: add one to the counter
- Receive stamp r: counter becomes max of t and r, plus one
- If a happened before b, then L of a is less than L of b
- The reverse is not true: smaller doesn't mean caused
**Maya:** A Lamport clock is one integer per process. On a local event or a send, add one and attach the value to the message. When you receive a message stamped r, set your counter to the larger of your own value and r, plus one.

**Arjun:** And what does that guarantee?

**Maya:** If event a happened before event b, then a's Lamport time is smaller than b's. Add the node ID as a tie breaker and you get a total order that's consistent with causality. That's cheap and useful, for example for ordering log entries.

**Arjun:** So if a's number is smaller, a came first?

**Maya:** No, and that's the catch. A smaller number does not mean a happened before b. Two events that never knew about each other still get different numbers, so the Lamport clock can't tell you when two writes were concurrent.

## The vector clock
<!-- show: points -->
- One counter per process, carried as a vector
- Local event or send: increment your own entry
- Receive: element-wise max, then increment your own
- Neither vector less or equal to the other: concurrent
**Maya:** A vector clock fixes that. Each process keeps one counter per process. On a local event or send, you increment your own entry. On receive, you take the element-wise maximum with the sender's vector, then increment your own entry.

**Arjun:** And how do I compare two events?

**Maya:** If every entry of a's vector is less than or equal to b's, and they're not equal, then a happened before b. If neither vector is less than or equal to the other, each one is ahead somewhere, so a and b are concurrent. Nobody saw the other's write. That's a conflict you have to resolve.

**Arjun:** So for our profile store, instead of comparing timestamps, each region would stamp its writes with a vector?

**Maya:** Yes. When two versions meet, compare their vectors. If one is before the other, keep the newer one safely. If they're concurrent, you know both regions changed the profile without seeing each other, and you handle it deliberately instead of silently throwing one away, which is what happened to your user.

## Both clocks on one timeline
<!-- show: diagram 1 -->
**Maya:** This diagram runs both clocks side by side for three processes. A writes x equals one: Lamport one, vector A one. Then A sends message one to B: Lamport two, vector A two.

**Arjun:** And meanwhile C writes x equals seven.

**Maya:** Independently. C has seen nothing, so it's Lamport one, vector C one. B receives message one, so its Lamport becomes three and its vector becomes A two, B one. B sends message two to C, Lamport four. When C receives it, C goes to Lamport five with vector A two, B two, C two.

**Arjun:** Now the note at the bottom.

**Maya:** Compare C's write with A's send. Lamport says C's write, at one, is less than A's send, at two. That looks like an order. But the vectors are C one versus A two. Each is ahead in a different entry, so they're concurrent. Lamport hides the conflict between A's x equals one and C's x equals seven. Vectors reveal it.

## What the Go demo does
<!-- show: points -->
- Lamport Clock with Tick and Observe, safe for concurrency
- Vector Clock is an immutable map of node to counter
- Compare returns equal, before, after or concurrent
- Process keeps both clocks for Local, Send and Receive
**Arjun:** How is it coded in the repo?

**Maya:** Lamport Clock has Tick for local events and sends, and Observe for receives, and it's safe for concurrent use. Lamport Stamp has a Less function that gives the total order with the node ID tie break.

**Arjun:** And the vector?

**Maya:** Vector Clock is a map from node name to counter, treated as immutable. Increment, Merge and Copy return new clocks, so a stamp attached to a message can never be changed later by its sender. Compare returns equal, before, after or concurrent, and missing entries count as zero. A Process keeps both clocks, and the example replays exactly the timeline from the diagram and prints both verdicts.

## Costs and limits
<!-- show: points -->
- Lamport: constant size, but blind to concurrency
- Vector: exact causality, but grows with participants
- Neither tells you anything about real time
- Detecting a conflict is only half the job
**Arjun:** Vectors sound strictly better. Why not always use them?

**Maya:** Size. A vector grows with the number of participants, and entries for departed nodes must be garbage collected. Systems bound it with version vectors per replica rather than per client, dotted version vectors, or pruning. With an unbounded set of writers, vector clocks are a bad fit.

**Arjun:** And if I need actual wall clock order?

**Maya:** Neither helps. Look at hybrid logical clocks, which CockroachDB and YugabyteDB use, or TrueTime style bounded uncertainty. And remember, detecting a conflict is only half the job. Your application still has to resolve concurrent values: merge them, use CRDTs, ask the user, or last writer wins with a tie breaker.

**Arjun:** Could I use these to agree on a leader?

**Maya:** No. Neither is a substitute for consensus when you need agreement. Dynamo used vector clocks to detect conflicting versions, and Riak used them before moving to dotted version vectors. Lamport's original paper from nineteen seventy-eight introduced the Lamport clock.

## What to remember
<!-- show: points -->
- Wall clocks can't order events across machines
- Lamport: cheap total order that respects causality
- Vector: tells newer apart from concurrent
- Concurrent writes still need a resolution strategy
**Arjun:** Let me summarise. Lamport gives one number per process, a cheap order that respects causality, but it can't spot concurrent writes. Vector clocks keep one counter per process, so comparing two vectors tells me before, after, or concurrent.

**Maya:** Exactly. Use Lamport when you need a cheap causal order. Use version vectors when replicas accept writes independently and you must tell newer from conflicting. Then decide how you'll resolve the conflicts.
