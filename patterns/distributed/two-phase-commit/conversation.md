# Two-Phase Commit

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the two-phase commit pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, I need to move money between two bank databases. Alice's account lives in bank A, Bob's in bank B. If I debit Alice and then the credit to Bob fails, money just disappears. How do I make both updates all or nothing?

**Maya:** That's the classic case for two-phase commit. You have several independent resource managers, each can fail or refuse on its own, and there's no shared log they all write to. Two-phase commit appoints a coordinator and splits the commit into a vote and a decision.

**Arjun:** Why two phases? Why not just tell both banks to commit?

**Maya:** Because if bank B then says no, bank A has already committed and you can't take it back. The first phase finds out whether everyone can commit before anyone does.

## The two phases
<!-- show: points -->
- Prepare: each participant stages writes, locks keys, votes
- A yes vote is a promise: it can commit and won't decide alone
- All yes: the coordinator durably logs commit, then tells everyone
- Any no: it logs abort; decisions are re-sent until acknowledged
**Arjun:** So what does prepare actually do?

**Maya:** The coordinator sends the writes to every participant. Each one checks its constraints, durably stages the writes, locks the affected keys, and votes yes, or votes no. A yes is a promise. From that moment it is able to commit, and it is not allowed to decide on its own.

**Arjun:** And phase two?

**Maya:** If every vote is yes, the coordinator durably logs commit. That log write is the commit point. Then it tells everyone to commit. If anyone voted no, it logs abort. Either way, it re-sends the decision until every participant acknowledges.

**Arjun:** Why does the vote have to be durable? It's just a yes.

**Maya:** Because it's a promise that has to survive a crash. If bank B votes yes, restarts, and forgets the staged writes, it can't keep the promise when commit arrives. Real participants write the prepared state to disk and fsync it before replying. The same goes for the coordinator's decision log.

## The blocking failure mode
<!-- show: diagram 1 -->
**Maya:** Now the scary part, and this diagram shows it. The coordinator sends prepare for transaction three: alice to fifty at bank A, bob to fifty at bank B. Both vote yes. Alice and Bob are staged and locked.

**Arjun:** And then the coordinator crashes.

**Maya:** Before logging any decision. Look at the note over both banks: they're in doubt. They can't commit, because maybe someone voted no. They can't abort, because maybe the coordinator logged commit and the other bank already applied it. So they hold their locks, and any read of alice or bob is blocked.

**Arjun:** For how long?

**Maya:** Until the coordinator comes back. Here it restarts, reads its log, and finds no decision for transaction three. So it presumes abort and sends abort to both banks. Only then are the locks released.

## Why presumed abort is safe
<!-- show: points -->
- Nobody commits without a logged commit decision
- No logged decision means it is safe to abort
- A logged commit is never turned into an abort
- All participant operations are idempotent
**Arjun:** Why is aborting safe? What if one bank had committed?

**Maya:** It can't have. A participant only commits after the coordinator logs commit and tells it so. If the log has no decision, nobody could have committed. That's presumed abort.

**Arjun:** And if the log does say commit, but a bank was down?

**Maya:** Then recovery re-sends commit until that bank acknowledges. A logged commit is never turned into an abort. Because every participant operation is idempotent, re-sending prepare, commit or abort is always safe.

## What the Go demo does
<!-- show: points -->
- Store is an in-memory participant with per-key locks
- It votes no on a negative balance or a locked key
- Coordinator Execute runs prepare in parallel, then decides
- Crash After Prepare and Recover show the blocking case
**Arjun:** How does the repo model the banks?

**Maya:** There's a Participant interface with Prepare, Commit and Abort. Store implements it as an in-memory key value store with per-key locks and staged writes per transaction. It votes no if a value would go negative, or if a key is locked by another transaction. Get on a locked key returns Err Locked, and In Doubt lists prepared but undecided transactions.

**Arjun:** And the coordinator?

**Maya:** Coordinator dot Execute runs phase one in parallel, decides, logs the decision, and delivers it. The example runs three transfers. The first commits. The second aborts because alice would go negative. For the third, the Crash After Prepare hook stops right after phase one, and the balances print as blocked. Then Recover aborts it and the locks are released.

## The costs
<!-- show: points -->
- The coordinator is a single point of failure for in-doubt work
- Two round trips plus durable log writes on every participant
- Locks are held across network round trips
- Every participant must support a prepared state
**Arjun:** This sounds correct. Why does everyone tell me to avoid it?

**Maya:** Blocking, first. In-doubt transactions hold locks, and those locks stall unrelated work until the coordinator returns. Second, latency and throughput: two round trips, durable log writes on every participant, and locks held the whole time.

**Arjun:** And compatibility?

**Maya:** Every participant needs a prepared state, like XA, or prepare transaction in PostgreSQL. Many brokers and SaaS APIs simply don't have one. Also note the demo's simplifications: its logs are in memory, and a conflicting transaction votes no immediately instead of waiting for the lock with a timeout.

## Fixing the blocking problem
<!-- show: points -->
- Three-phase commit tries to remove blocking
- Spanner replicates the coordinator's log with consensus
- CockroachDB also runs two-phase commit over replicated shards
- Kafka transactions use a similar coordinator protocol
**Arjun:** Has anyone fixed the blocking?

**Maya:** Three-phase commit tries to. The more common fix is to replicate the coordinator's log with consensus, Paxos or Raft. Spanner and CockroachDB run two-phase commit across shards, with each participant replicated by consensus, so one machine dying doesn't leave transactions in doubt.

**Arjun:** So when should I use it?

**Maya:** Inside a single trust domain, with few participants that support it, where atomicity is mandatory. Distributed SQL databases, or XA between a database and a queue in the same data centre. Avoid it across services or organisations, over high latency links, or when participants can't hold locks. Use a saga or a transactional outbox instead.

## What to remember
<!-- show: points -->
- Prepare collects promises; the logged decision is the commit point
- A coordinator crash leaves participants blocked and locked
- Recovery presumes abort when no decision was logged
- Prefer sagas or an outbox across services
**Arjun:** Let me sum it up. Phase one collects yes votes, which are binding promises. Phase two logs the decision and delivers it until everyone acknowledges.

**Maya:** And the weak spot: if the coordinator dies between the phases, participants are stuck holding locks until it recovers and presumes abort.

**Arjun:** So it's great inside one database system, and painful across services.

**Maya:** Exactly. The saga and transactional outbox pages, linked from the main page, are the usual alternatives when you cross service boundaries.
