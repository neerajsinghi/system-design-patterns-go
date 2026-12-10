# Optimistic Locking

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the optimistic locking pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Two people, one seat
<!-- show: title -->
**Arjun:** Maya, we sold the same concert seat twice last night. Both buyers got a confirmation email. The code is simple: read the seat, check it's free, write booked by me. There's no error in the logs at all.

**Maya:** That's the lost update. Alice reads seat A one: free. Bob reads it: free. Alice writes hers. Bob writes his. Both writes succeed, and the database says the seat is Bob's. Alice wasn't rejected, she was silently overwritten.

**Arjun:** But each step is in a transaction.

**Maya:** Separately, yes. The read and the write are different statements, and read committed, the default isolation level in most databases, lets the second writer straight through. Each writer's decision was correct for the data it read. That data was just stale by the time it wrote.

## Versions and compare and set
<!-- show: points -->
- Every record carries a version that goes up on each write
- Read the value and its version, decide without a lock
- Write only if the version is still the one you read
- On conflict, re-read and decide again, with a retry limit
**Maya:** The fix is to give every record a version that goes up by one on every write. You read the value and its version. You decide what to write, without holding any lock. Then you compare and set: write only if the version is still the one you read. The check and the write happen as one atomic step in the store.

**Arjun:** And if the version moved?

**Maya:** Someone else wrote first, so your decision is based on stale data. Re-read and decide again. And bound the retries. If you keep losing, stop with a too many conflicts error instead of spinning forever.

## The race, replayed
<!-- show: diagram 1 -->
**Maya:** Here's the same race with versions. Alice gets A one: free at version zero. Bob gets it too: free at version zero. Alice does compare and set, expecting zero. It succeeds, and the seat is now version one.

**Arjun:** Then Bob sends his compare and set, also expecting zero.

**Maya:** And the store answers with a conflict error, because it's now at version one. So Bob retries: he reads again and sees alice at version one. His decision function looks at that and refuses with seat already taken. Bob gets a proper error instead of a fake confirmation.

**Arjun:** Why is it called optimistic?

**Maya:** Because it assumes conflicts are rare and only pays when they happen. The pessimistic alternative locks the record before reading and holds the lock until the write. No conflicts, but everyone else waits, and a slow or crashed lock holder blocks the key.

## Why a version, not the value
<!-- show: points -->
- Values can come back: free, booked, free again
- A value check cannot see that history
- Versions only increase, so they never repeat
**Arjun:** Couldn't I skip the version column and just write where the seat is still free?

**Maya:** That compares the value, and values come back. Bob reads A one: free. Carol books it, then cancels, so it's free again. Bob's check passes, even though the seat had a whole history since he looked: maybe a hold, a price change, another checkout. That's the A B A problem.

**Arjun:** And a version never comes back.

**Maya:** Exactly. It goes zero, one, two, so Bob's write at version zero is rejected at version two. It's the same reason lock-free data structures pair pointers with counters, and why fencing tokens are monotonic.

## What the Go demo does
<!-- show: points -->
- Naive writes: five emails for one seat
- Compare and set: Bob gets a conflict, then seat already taken
- A thousand goroutines: exactly one booking
**Maya:** The example starts naive. Five buyers open seat A one at the same moment using Put, the unconditional write. Five confirmation emails, one seat, and it belongs to erin. Four people will turn up with a ticket the database doesn't know about.

**Arjun:** Then the versioned Store?

**Maya:** Same interleaving with Compare And Set: Bob gets a version conflict, and when he retries through the Update function he sees alice and gets seat already taken. Then a thousand goroutines call Update for the same seat. Exactly one booking, nine hundred and ninety-nine told the seat is taken, one write.

**Arjun:** Anything to watch in Update itself?

**Maya:** Your function may run once per attempt, so it must be pure. Don't send emails or charge cards inside it. Do that after Update succeeds.

## Contention changes everything
<!-- show: points -->
- Low contention: every first attempt succeeds
- One hot pool, five attempts: only five of a hundred sold
- A hundred attempts: all sold, but over five thousand tries
- Hot keys want a lock, an atomic decrement or a queue
**Arjun:** So I can use this for the general admission ticket pool too?

**Maya:** That's where it falls apart. The demo runs a hundred buyers in worst-case lock-step rounds. When each buyer books a different seat, a hundred attempts, zero conflicts. When all of them decrement one shared pool with five attempts each, only five tickets sell and ninety-five buyers are turned away from a pool that still has tickets.

**Arjun:** And a bigger retry budget?

**Maya:** With a hundred attempts, all hundred sell, but it takes over five thousand attempts, about fifty per sale. A single mutex sells all hundred with a hundred writes. For a hot key, use a lock per key, an atomic decrement in the store, sharded counters, or a queue.

## Where it fits
<!-- show: points -->
- Profiles, documents, carts, specific seats, Kubernetes objects
- Version travels with an edit form submitted minutes later
- SQL: update where version equals the one you read
- HTTP: ETag with If-Match, answered with four twelve
**Arjun:** So where does it shine?

**Maya:** Records that are rarely written by two people at once: a profile, a document, a cart, a specific seat. It's great when a user opens an edit form and submits minutes later, because the version travels with the form and no lock is held. In SQL, it's an update with where version equals the expected one; if zero rows changed, someone beat you. DynamoDB has conditional writes, Kubernetes returns a conflict on a stale resource version, and HTTP uses ETags with If-Match.

**Arjun:** Any other limits?

**Maya:** It's unfair, there's no queue, and it only protects one record. Invariants across records need a transaction or a saga.

## What to remember
<!-- show: points -->
- Read value and version, write only if unchanged
- Conflicts become errors, not silent overwrites
- Compare versions, not values, to avoid A B A
- Great for rare conflicts, wrong for hot keys
**Arjun:** Let me play it back. Read the value with its version, decide without a lock, compare and set, and on a conflict re-read and decide again with a retry limit. Use versions, not values. And for hot keys, pick something else.

**Maya:** That's it. If a seat has to be held while the buyer pays, combine this with the reservation hold pattern on the main page.
