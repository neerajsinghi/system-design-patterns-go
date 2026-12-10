# Scenario: The Consumer Credits the Same Order Twice

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the consumer double processing scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## Double points after a deploy
<!-- show: title -->
**Arjun:** Maya, we rolled out a new build of the loyalty service on Tuesday. Within the hour, customers were getting two "you earned points" emails for one order, and double points in their accounts. Nobody even touched the loyalty code in that release.

**Maya:** The loyalty service reads order events from a Kafka-style topic, credits points and sends the email?

**Arjun:** Right. And while we were still looking, a second alert fired. Consumer lag climbing and not coming down. One instance is in a crash loop, dying on the same event every restart, and every restart produces another batch of duplicate emails.

**Maya:** Two incidents that look separate but share one root. Let's start with the timing of the duplicates.

## Reading the symptoms
<!-- show: points -->
- Duplicates cluster around each instance restart in the rolling deploy
- Every duplicate was processed seconds before an instance was killed
- One partition's committed offset stops moving; its lag keeps growing
- Same offset, same parse error on every restart
**Arjun:** The duplicates line up with each restart in the rolling deploy. Every duplicate is an event processed in the few seconds before an instance was killed.

**Maya:** That tells me the side effect happened, but the offset wasn't committed. And the crash loop?

**Arjun:** One partition's committed offset has stopped moving, and the logs show the same offset and the same parse error on every restart. Some customers on that instance have been credited three, four, even five times for one order.

## Root cause one: commit after the side effect
<!-- show: points -->
- Offsets are auto-committed every five seconds
- A kill lands after the credit but before the commit
- The new owner resumes from the last committed offset
- Nothing remembers those events were already applied
**Maya:** Here's the first root cause. The consumer auto-commits its position every five seconds, separately from the credit. A deploy kills an instance with up to five seconds of events already credited but not committed. The partitions are reassigned, the new owner starts from the last committed offset, and those events are credited again.

**Arjun:** Then why not just commit the offset before processing?

**Maya:** Because then a crash between the commit and the credit loses the event. That's at-most-once. Losing a customer's points is usually worse than crediting them twice. The way out isn't reordering the two writes, it's making the second application harmless.

## Root cause two: the poison event
<!-- show: points -->
- One order event has no currency field; the calculation fails
- The exception escapes the poll loop and the process exits
- On restart it replays from before the poison event, then crashes again
- Each crash and restart is a rebalance that pauses the whole group
**Arjun:** And the crash loop is a separate bug?

**Maya:** Related. One order event has no currency field, and the points calculation fails. The exception escapes the poll loop, the process exits, and Kubernetes restarts it. The restarted consumer resumes from the last commit, which is before the poison event. So it re-credits everything up to that event, reaches it, and crashes again.

**Arjun:** So every lap of the loop is another round of duplicates.

**Maya:** Exactly, and the partition can never get past it. Worse, each crash and each restart triggers a rebalance. The whole group pauses twice per lap, so lag builds even on partitions that never saw the bad event.

## The fix: inbox plus dead-letter queue
<!-- show: points -->
- Credit points and insert the event ID into an inbox, in one transaction
- Skip any event already in the inbox
- On error, send the event to a retry queue and commit past it
- After 3 failed attempts, park it in a DLQ and alert on its depth
**Arjun:** So what's the fix?

**Maya:** Two patterns. First, an idempotent consumer with an inbox. Credit the points and insert the event ID into an inbox table in the same database transaction. Skip any event already in the inbox. Now a replayed event is a no-op, however it got replayed: deploy, rebalance or crash.

**Arjun:** And the poison event?

**Maya:** Catch handler errors and hand the event to a retry queue instead of crashing, then commit past it. A transient failure, like an email service returning five oh three, succeeds on a later attempt. After three failed attempts, park the event in a dead-letter queue and alert on its depth. Once the parser fix ships, redrive it, and with its original ID it's credited exactly once.

## Why the two fixes need each other
<!-- show: points -->
- The retry queue and the redrive are both at-least-once
- A replayed offset can feed the retry queue twice
- They stay safe only because the inbox makes repeats harmless
**Arjun:** Couldn't I just add the dead-letter queue and skip the inbox?

**Maya:** No, the two fixes protect each other. The retry queue and the redrive are both at-least-once. A redrive can race a late retry, and a replayed offset can feed the retry queue twice. They only stay safe because the inbox makes a second application harmless.

**Arjun:** Kafka has exactly-once semantics. Wouldn't that cover it?

**Maya:** Only when the side effect is another Kafka write. Transactions commit consumed offsets and produced records atomically. A database credit and an email are outside that transaction. You still need an inbox, or to store the offset in the same database transaction as the credit.

## What the Go simulation shows
<!-- show: points -->
- 3,585 events over 6 partitions, three instances, five-minute run
- Broken: 115 events applied more than once, worst one five times
- Fixed: zero duplicates, zero lost, zero crashes
- Max lag drops from 637 to 190; nothing stuck behind the poison event
**Arjun:** How does the repo reproduce all this?

**Maya:** One simulated clock over three hundred seconds. A seeded generator produces about three and a half thousand order events on a log with six partitions, read by three instances that auto-commit every five seconds. The rolling deploy kills each instance four seconds after a commit, so every kill lands after the side effect and before the commit. A poison event arrives at two minutes, and a second event fails twice with an email five oh three before succeeding.

**Arjun:** And the numbers?

**Maya:** Broken loses nothing, but applies a hundred and fifteen events more than once, two hundred and four extra credits, the worst event five times. It crashes six times and holds two hundred and nine events behind the poison event for eighty seconds. Fixed: zero duplicates, zero lost, zero crashes. The inbox skips all one hundred and twenty-seven redeliveries, and the poison event waits in the dead-letter queue until the redrive.

## Costs and follow-ups
<!-- show: points -->
- The inbox grows by one row per event until pruned
- Keep rows longer than the longest plausible replay
- Retrying one event out of order breaks per-key ordering
- Page on DLQ depth and on lag growing for minutes
**Arjun:** What does the fix cost?

**Maya:** The inbox grows by one row per event, three thousand five hundred and eighty-five here, until you prune it. Keep rows longer than the longest plausible replay, like a dead letter that sat for a week. And moving a failed event to a retry queue breaks per-customer ordering. For points that's fine, because addition commutes. For order state transitions, park the whole key instead.

**Arjun:** And what should page someone next time?

**Maya:** Dead-letter queue depth above zero, and consumer lag growing for several minutes. Duplicates never show up as errors, and a crash loop is easy to read as "restarting, will recover". Lag and queue depth reveal both.

## What to remember
<!-- show: points -->
- Commit after processing means at-least-once: expect duplicates
- Record each event ID in an inbox in the same transaction as the effect
- Never let one bad event crash the consumer; retry, then dead-letter
- Alert on lag and DLQ depth, not just errors
**Arjun:** So: committing after the side effect means replays on every kill, the inbox makes replays harmless, and the dead-letter queue stops one bad event from stalling a partition.

**Maya:** That's it. At-least-once delivery is the normal case, not a bug. Design every consumer so the second time it sees an event, nothing happens.
