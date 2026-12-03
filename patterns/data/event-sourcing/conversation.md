# Event Sourcing

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the event sourcing pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Where did the money go?
<!-- show: title -->
**Arjun:** Maya, support escalated a ticket. A customer says their balance was wrong last Tuesday, and I can't prove anything. Our accounts table just says balance four hundred and sixty. Every update overwrote the old value, and the audit log doesn't even match the real data.

**Maya:** That's the classic problem with storing only current state. An update throws away the earlier value and the reason it changed. You can't answer what the balance was on Tuesday, or why it moved, because that history is gone.

**Arjun:** So what would you store instead?

**Maya:** The events themselves. Opened, deposited five hundred, withdrew one hundred and twenty, deposited eighty. Those facts are the source of truth. The balance is just something you compute from them.

## The moving parts
<!-- show: diagram 1 -->
**Maya:** Look at the diagram. A command comes in, withdraw one hundred and twenty. The aggregate, which is the account, validates it against its current state. Is it open, is there enough money. If yes, it produces a Withdrawn event.

**Arjun:** And that goes into the event store.

**Maya:** Into an append-only stream for that account, along with the version the writer expects the stream to be at. To get current state, you replay the events, a left fold. With a snapshot, say at version one hundred, you start from the snapshot and replay only what came after.

**Arjun:** And the arrow that says replay to v2?

**Maya:** That's a temporal query. Stop replaying at version two and you see the account exactly as it was then. And on the right, the same stream feeds projections, the read models you query across many accounts.

## Commands versus events
<!-- show: points -->
- Commands can be rejected, events cannot
- Events are facts in the past tense
- One apply function is the only place state changes
- The same apply runs for new events and for replay
**Arjun:** What's the difference between a command and an event? They look similar.

**Maya:** A command is a request that can fail. Withdraw four hundred might be rejected for insufficient funds. An event is a fact that already happened, so applying it never fails. If replaying an event could fail, you couldn't trust your history.

**Arjun:** How does the code keep those separate?

**Maya:** There's exactly one place state changes, an apply function on the state. Commands validate and then raise an event, which calls apply and queues the event as pending. Replay calls the same apply. So new events and historical events can never be interpreted differently.

**Arjun:** And what stops two requests from appending conflicting events to the same account?

**Maya:** The expected version. Every append says which version it expects the stream to be at. If someone else appended first, the store rejects the write, and the caller reloads and retries. It's optimistic concurrency per aggregate, and it scales well because each account is checked on its own.

## What the Go demo does
<!-- show: points -->
- Account starts at four hundred and sixty after four events
- At version two the balance was five hundred
- A concurrent double spend is caught with a concurrency error
- Snapshots cut replay from one thousand and one events to one
**Maya:** The example event-sources a bank account. It opens the account for Ada, deposits five hundred, withdraws one hundred and twenty, deposits eighty, and saves through the Repository. Loading it folds four events into a balance of four hundred and sixty. Load At version two shows a balance of five hundred.

**Arjun:** And the concurrency part?

**Maya:** Two requests both load version four and both try to withdraw four hundred. Request one saves fine. Request two says it expects version four, but the stream is now at five, so the store returns its concurrency error. Request two reloads, retries, and is correctly refused, because only sixty is left.

**Arjun:** So that's optimistic concurrency stopping a double spend.

**Maya:** Exactly. Then a busy account gets one thousand small deposits with a snapshot every fifty events. Loading with the snapshot replays one event. Without it, one thousand and one.

## Snapshots and long streams
<!-- show: points -->
- Replay cost grows with stream length
- A snapshot stores the folded state at version N
- Temporal queries ignore snapshots newer than the target
**Arjun:** Why not snapshot every single event, then?

**Maya:** Then you've rebuilt a current-state table with extra steps. Snapshots are a cache, not the truth. Store one every so often, and on load replay only what's newer. In the repo, Save writes a snapshot whenever the version crosses a multiple of the snapshot interval.

**Arjun:** But a snapshot could be newer than the version I'm asking about.

**Maya:** Right, so Load At deliberately ignores snapshots and replays from the beginning up to the version you asked for. Correctness first, speed second.

## The hard parts nobody mentions
<!-- show: points -->
- Event schemas live forever: plan versioning and upcasting
- Queries across aggregates need projections, often CQRS
- Deleting personal data needs crypto-shredding or rewrites
- Steep learning curve, and overkill for CRUD
**Arjun:** This sounds great. Why isn't everything built this way?

**Maya:** Because the costs are real. Events are stored forever, so their schemas live forever. When you change an event's shape, you need versioning and upcasting so old events still replay. And asking a question across many accounts, like everyone with a balance under ten, needs a projection. That's why it usually pairs with CQRS.

**Arjun:** And deletion?

**Maya:** That's the nasty one. If a user asks you to delete their data, you can't just remove rows from an append-only log. You need crypto-shredding, where you throw away the key that encrypted their data, or rewriting the stream. Plan for it on day one.

## When to use it
<!-- show: points -->
- Ledgers, payments, order lifecycles, inventory, workflows
- Domains that already think in events
- Avoid for simple CRUD or data with no meaningful history
**Arjun:** So where does it actually pay off?

**Maya:** Wherever history and auditability matter. Accounting ledgers are the original form: the balance is derived from the entries. Payments, order lifecycles, inventory, workflow engines, collaborative editing. Git is a good mental model too, an append-only history of commits that the working tree is derived from.

**Arjun:** And a settings page for user preferences?

**Maya:** Skip it. No one needs the history of a dark mode toggle. If the team can't invest in event versioning and projections, a plain table with an audit log is the honest choice.

## What to remember
<!-- show: points -->
- Store what happened, derive what is
- Commands validate, events never fail
- Expected version stops lost updates
- Snapshots speed replay, projections answer queries
**Arjun:** Let me play it back. I store facts in an append-only stream per aggregate. State is a replay of those facts. Writes say which version they expect, so two racing writers can't both win. And snapshots keep long streams fast.

**Maya:** Perfect. And when you need to query across aggregates, build projections. The CQRS and materialized view patterns linked on the main page pick up exactly there.
