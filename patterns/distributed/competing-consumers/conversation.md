# Competing Consumers

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the competing consumers pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## One worker is not enough
<!-- show: title -->
**Arjun:** Maya, our image resize jobs are piling up. One worker handles them, and after a big upload the backlog takes an hour to clear. I want to add more workers, but I'm scared of two problems. Two workers grabbing the same job, and a worker crashing halfway and losing the job.

**Maya:** Both are solved by the competing consumers pattern. You put jobs on a shared work queue, and N workers pull from it. Each message goes to exactly one worker at a time. The trick that handles crashes is the visibility timeout.

**Arjun:** What's a visibility timeout?

**Maya:** Think of it as a lease. When a worker receives a message, the queue hides it for, say, thirty seconds. If the worker acks within that time, the message is deleted. If not, it becomes visible again and another worker can take it.

## A crash and a redelivery
<!-- show: diagram 1 -->
**Maya:** The diagram walks through it. Worker A calls Receive and gets message one with receipt r1, hidden for thirty seconds. Then worker A crashes, or just hits a long garbage collection pause.

**Arjun:** And worker B polls in the meantime?

**Maya:** It gets nothing visible, because message one is in flight. Then thirty seconds pass, and message one becomes visible again. Worker B receives it with a new receipt, r2, and it's marked as attempt two.

**Arjun:** Then worker A wakes up and acks with r1. What happens?

**Maya:** The queue says stale receipt and refuses. Only the current, unexpired receipt can ack. That stops a zombie worker from deleting a message someone else now owns. Finally B acks with r2, and the message is deleted.

**Arjun:** But if A had actually finished the resize before it froze, the job just ran twice.

**Maya:** Exactly. That's the core trade-off. This gives you at-least-once delivery, not exactly-once.

## The four steps
<!-- show: points -->
- Receive hides the oldest visible message for a lease
- Ack deletes it when the work is done
- An expired lease makes it visible for redelivery
- After too many receives, it goes to a dead-letter queue
**Arjun:** So what happens to a job that always fails, like a corrupt image?

**Maya:** It would be redelivered forever and waste a worker each time. So the queue counts receives. After Max Receives attempts, the poison message moves to a dead-letter queue, where it stops blocking work and a human can inspect it.

**Arjun:** Is the move immediate when the last attempt fails?

**Maya:** In this implementation it's lazy, like SQS. A message that's already been received Max Receives times is moved to the dead-letter queue on the next receive attempt.

**Arjun:** And scaling is just adding workers?

**Maya:** For independent jobs, yes. Throughput grows with worker count, because each message has one owner at a time and workers never coordinate with each other. They only talk to the queue. If the queue starts filling faster than workers drain it, you either add consumers or apply backpressure upstream.

## Picking the timeout
<!-- show: points -->
- Too short: healthy but slow work runs twice
- Too long: crashed work waits a long time to retry
- Long jobs should extend their lease with a heartbeat
- Handlers must be idempotent
**Arjun:** How do I pick thirty seconds versus five minutes?

**Maya:** Too short, and a healthy but slow worker gets its job redelivered and duplicated. Too long, and a job from a crashed worker sits hidden for ages before anyone retries it. For jobs with variable length, the worker should extend its lease with a heartbeat while it works. The repo's example leaves that out.

**Arjun:** And since duplicates happen anyway?

**Maya:** Make the handlers idempotent. Charging a card twice because of a redelivery is the bug you'll actually hit. Use an idempotency key so the second run notices the first already happened.

## What the Go demo does
<!-- show: points -->
- New Queue takes a visibility timeout, max receives, a clock
- Manual Clock makes timeouts instant and deterministic
- Ack and Nack accept only the current receipt
- Run Workers starts N goroutines and waits for them
**Arjun:** How is the repo's version built?

**Maya:** New Queue takes a config with the visibility timeout, Max Receives and a clock. The clock is injectable, so tests use a Manual Clock and can jump forward thirty-one seconds instantly. Receive scans in first in, first out order for a visible message, bumps its receive count, issues a fresh receipt and pushes its visible time forward.

**Arjun:** You said its ack is strict.

**Maya:** Stricter than SQS. Ack and Nack only accept the current unexpired receipt. SQS may accept a late ack if nobody else has received the message yet. Run Workers starts N competing goroutines. If the handler returns nil, it acks. If it returns an error, it nacks. The returned wait function blocks until all workers exit, so nothing leaks.

**Arjun:** And the example?

**Maya:** It replays the diagram: crash, redelivery, a stale ack refused. Then a malformed payload fails three times and lands in the dead-letter queue. Finally three workers process thirty jobs, with job seven failing once and being retried, and the queue ends empty.

## Ordering and other limits
<!-- show: points -->
- Only roughly first in, first out: retries reorder
- Use partitioned queues when per-key order matters
- Not for every consumer needing every message
- Not when the caller needs a synchronous result
**Arjun:** Do jobs still come out in order?

**Maya:** Only roughly. Retries and parallel workers reorder things. If job five fails and is redelivered, job six may finish first. When per-key order matters, use partitioned queues, like Kafka partitions or SQS FIFO message groups.

**Arjun:** When shouldn't I use this at all?

**Maya:** When every consumer needs every message, that's pub sub, not a work queue. When you need strict global ordering. Or when the caller needs a synchronous answer. Also remember the repo's queue is in memory on one node. A real one persists and replicates messages.

**Arjun:** Which real systems work like this?

**Maya:** Amazon SQS, with visibility timeouts, receipt handles and a max receive count that redrives to a dead-letter queue. RabbitMQ queues with manual acks and several consumers. Google Cloud Pub Sub subscriptions with ack deadlines. And job runners like Sidekiq and Celery.

## What to remember
<!-- show: points -->
- Shared queue, many workers, one owner per message
- A visibility timeout turns a crash into a redelivery
- Stale receipts can't ack: zombies can't delete work
- At-least-once: make every handler idempotent
**Arjun:** Let me summarise. Many workers pull from one queue. Receiving a message leases it. Ack deletes it, and an expired lease means redelivery. Poison messages go to the dead-letter queue after a few tries.

**Maya:** Right. And because a slow worker can finish after its job was redelivered, it's at-least-once. Tune the timeout, heartbeat long jobs, and make the handlers idempotent.
