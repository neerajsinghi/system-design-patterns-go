# Dead-Letter Queue

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the dead-letter queue pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## One bad message, hours of delay
<!-- show: title -->
**Arjun:** Maya, our refund consumer was stuck for three hours last night. One refund event had a nil currency, the handler failed, and the consumer kept retrying it. Everything for that user's partition piled up behind it. Retrying is supposed to make things more reliable, isn't it?

**Maya:** Retrying is right for most failures: a timeout, a deadlock, a downstream that's restarting. But some messages will never succeed, however often you try. A malformed payload, a bug for one record type, or a downstream that returns forbidden forever for one tenant. Those are poison messages, and they need somewhere to go.

**Arjun:** And what's the damage if they just keep retrying?

**Maya:** It depends on the queue. In an ordered queue, like a Kafka partition or an SQS FIFO group, it blocks everything behind it. That's head of line blocking, and it's what hit you. In an unordered queue, good messages get through, but the poison ones burn worker time forever, inflate latency, and hide in the retry noise, so nobody gets paged.

## The flow
<!-- show: diagram 1 -->
**Maya:** Follow the diagram. The producer puts a message on the main queue, and the consumer receives it as attempt n. If it succeeds, ack and delete.

**Arjun:** And on a transient error?

**Maya:** If n is less than K, the message is hidden for a backoff that grows with each attempt, then goes back to the queue. Other messages flow in between, so one bad message doesn't hog the worker.

**Arjun:** And the arrow down to the dead-letter queue?

**Maya:** Two ways in. Either the attempt count reaches K, or the consumer wrapped the error as Permanent, meaning don't bother retrying, like a parse error. The dead letter keeps the reason, the attempt count, and the first and last failure times, so triage is fast.

**Arjun:** Then depth greater than zero triggers an alert.

**Maya:** Yes, and that's not optional. Anything in the dead-letter queue is a bug or an incident that needs a human. After the fix, you redrive: messages go back to the main queue with the same IDs and attempts reset, so an idempotent consumer can still deduplicate.

## The ordering problem
<!-- show: points -->
- Parking one message lets later ones on its key overtake it
- Option one: park the whole key and redrive it together
- Option two: stop the partition and page someone
- Option three: make the consumer tolerate reordering
**Arjun:** Wait. If I park a refund and keep processing that user's later events, they're applied out of order.

**Maya:** Exactly, parking breaks per-key order. If order matters, like an account ledger or a state machine, you have three options. Park the whole key, so every later message for that key also goes to the dead-letter queue and comes back together on redrive. Stop the partition and page someone. Or make the consumer tolerate reordering, using versions, last writer wins, or commutative updates.

**Arjun:** Parking the whole key delays healthy messages too.

**Maya:** It does. That's the price of keeping order. You trade latency on one key for correctness.

## What the Go demo does
<!-- show: points -->
- Options: max attempts, backoff, visibility timeout
- Nack records a failure; Permanent skips the retries
- Redrive moves dead letters back with the same IDs
- Per key order and park key keep a key in sequence
**Arjun:** What does the repo's queue offer?

**Maya:** New takes options. With Max Attempts defaults to five, and Retry Forever turns the dead-letter queue off to show the problem. Backoff defaults to one second, doubling up to a minute. The visibility timeout defaults to thirty seconds. And there are per key order and park key options.

**Arjun:** How does a consumer use it?

**Maya:** Send enqueues, Receive returns the oldest visible message with a fresh receipt, Ack deletes, and Nack records a failure with its error. Process One does all of it with a handler. If the lease runs out because the consumer crashed, that counts as a failed attempt, and the old receipt is rejected.

**Arjun:** And recovery?

**Maya:** Redrive takes an optional filter and moves matching dead letters to the back of the main queue, with the same ID, payload and sent time. With park key on, redrive brings a parked key back as a whole, in order. Next Visible tells a simulation when to jump its fake clock instead of sleeping.

## The simulation results
<!-- show: points -->
- Four hundred events, eight keys, four poison
- Ordered, no DLQ: four keys stuck, one hundred thirteen events
- Unordered with DLQ: all good events done, no added latency
- Park key: order kept, one hundred nine good events held
**Arjun:** Does the example show real numbers?

**Maya:** It sends four hundred events over eight keys, with four poison: two refunds hitting a bug, and two in a legacy format that throw a permanent parse error. One consumer runs at about ninety per cent utilisation. Ordered with no dead-letter queue, only two hundred eighty-seven of three hundred ninety-six good events finish, and one hundred thirteen stay stuck.

**Arjun:** And unordered without one?

**Maya:** All good events finish, but the ninety-ninth percentile latency doubles to ninety milliseconds, and the four poison events retry forever. With a dead-letter queue and K of five, latency stays at forty-five milliseconds and poison costs just twelve attempts. Then the fixes deploy, the redrives run, and all four hundred IDs are applied once, with no duplicates and nothing out of per-key order.

## Getting K and the errors right
<!-- show: points -->
- K too low parks short blips as dead letters
- K too high delays parking by K attempts of backoff
- Misclassifying transient as permanent loses good work
- No backoff jitter in this demo; production needs it
**Arjun:** How do I choose K?

**Maya:** It's a guess. Too low, and a short downstream blip parks perfectly good messages. Too high, and a real poison message takes K attempts times the backoff before it's parked. Also be careful with Permanent. If you misclassify a transient error as permanent, good messages go straight to the dead-letter queue.

**Arjun:** Anything the demo simplifies?

**Maya:** It's in memory, single process, and Receive scans linearly. The dead-letter queue is a slice on the same object, not a separate queue with its own retention. Backoff has no jitter, which production retries want. And real systems often add retention and an expiry alert on the dead-letter queue itself.

## When to use it, and the trap
<!-- show: points -->
- Use for job queues, event consumers, webhooks, CDC
- Pair it with an idempotent consumer
- Never a silent bin: it needs an owner and an alert
- SQS, RabbitMQ, Kafka Connect, Azure Service Bus
**Arjun:** Where does this belong?

**Maya:** Any asynchronous consumer that retries: job queues, event consumers, webhook delivery, notification fan-out, change data capture and ETL pipelines. Always pair it with an idempotent consumer, because retries and redrives mean duplicates.

**Arjun:** And the trap?

**Maya:** Using it as a silent bin. Without an alert and an owner, a dead-letter queue converts a visible outage into invisible data loss. SQS has redrive policies, RabbitMQ has dead-letter exchanges, Azure Service Bus has max delivery count. Kafka has no built-in one, so it's a convention, like Kafka Connect's dead-letter topic or Spring Kafka's retry topics.

## What to remember
<!-- show: points -->
- Bound retries with backoff, then park the message
- Permanent errors skip straight to the DLQ
- Alert on any DLQ depth above zero
- Redrive with stable IDs after the fix
**Arjun:** Let me summarise. Retry with growing backoff, up to K attempts. Permanent errors skip straight to the dead-letter queue. Alert when it's not empty, fix the bug, and redrive with the same IDs. And if order matters, park the whole key.

**Maya:** That's it. One bad message should cost a few attempts and a page, not a stalled partition or a worker burning forever.
