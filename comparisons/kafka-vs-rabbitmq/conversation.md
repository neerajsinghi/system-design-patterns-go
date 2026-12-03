# Kafka vs RabbitMQ

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between Kafka and RabbitMQ. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we're adding an order service, and half the team wants Kafka while the other half wants RabbitMQ. Aren't they basically the same thing? You put messages in, something takes them out.

**Maya:** They both move messages between services, but they think about those messages very differently. Kafka treats them as a history that people read. RabbitMQ treats them as jobs that get handed out and then forgotten. Once you see that difference, most of the choice makes itself.

## Kafka is a log, not a queue
<!-- show: diagram 1 -->
**Maya:** Start with Kafka. A topic is split into partitions, and each partition is an append-only file. The producer hashes the message key to pick a partition, so every event for one order lands in the same partition, in order.

**Arjun:** And when a consumer reads a message, Kafka deletes it?

**Maya:** No, and that's the key idea. Reading changes nothing in the data. Each consumer group just remembers an offset, a bookmark, per partition. Group A here is near the end, and group B is way back at offset 3, maybe replaying after a bug. They don't affect each other at all.

**Arjun:** So messages just pile up forever?

**Maya:** They stay for a retention period you configure, like seven days or a size limit, whether anyone read them or not. Compacted topics even keep the latest value for every key indefinitely. That's why a brand new service can start from offset zero and rebuild its whole state.

## RabbitMQ is a router that hands out work
<!-- show: diagram 2 -->
**Maya:** RabbitMQ works the other way. A publisher sends a message to an exchange with a routing key, and bindings decide which queues get a copy. Here, order dot created goes to billing, and anything starting with order goes to audit.

**Arjun:** Then a consumer picks it up from the queue?

**Maya:** The broker pushes it to one of the consumers on that queue, up to a prefetch limit. The consumer does the work and sends an ack, and the message is gone. If the consumer crashes before acking, the broker gives the message to someone else. If it keeps failing past a delivery limit, it goes to a dead-letter exchange.

**Arjun:** So RabbitMQ tracks every single message, while Kafka only tracks a bookmark per group.

**Maya:** Exactly. That per-message tracking is what gives RabbitMQ acks, retries, priorities and dead-lettering out of the box. It's also why Kafka is cheaper at very high, sustained volume: there's much less bookkeeping per message.

## Ordering and parallelism
<!-- show: points -->
- Kafka orders records within one partition, nowhere else
- One partition has one owner per consumer group
- Adding partitions later remaps keys and breaks per-key order
- RabbitMQ redeliveries can reorder messages with many consumers
**Arjun:** People say Kafka guarantees ordering. Is that true?

**Maya:** Only inside a partition. A topic with twelve partitions has twelve separate orders. So you pick the key carefully. If everything about one account must stay in order, the account ID is the key.

**Arjun:** What's the catch?

**Maya:** Parallelism. In a classic consumer group, one partition has one owner. If you have six partitions and twenty consumers, fourteen of them sit idle. And if you add partitions later, keys hash to different partitions, so ordering breaks across that change. Plan partitions for your peak consumer count up front.

**Arjun:** And RabbitMQ?

**Maya:** A queue is first in, first out, but with several consumers a nack or a crash puts a message back, and it can be processed after newer ones. If order matters there, use a single active consumer or a stream.

## Poison messages and retries
<!-- show: points -->
- Kafka commits an offset: everything before it is done
- A record that always fails blocks its partition
- RabbitMQ acks, nacks and dead-letters each message
- Kafka 4.2 share groups add per-record acknowledgement
**Arjun:** What happens with a message that always fails, like bad JSON?

**Maya:** In Kafka, that's painful. A consumer commits an offset that means everything before this point is done. It can't skip one record and come back later. So a poison record blocks its partition until your code catches it, writes it to a dead-letter topic you built yourself, and moves past it. Delayed retries usually mean extra retry topics.

**Arjun:** And in RabbitMQ it's built in.

**Maya:** Right. You nack one message, the broker counts deliveries, and quorum queues dead-letter it after the limit, twenty by default since version 4.0. For independent jobs with the occasional bad input, that's a lot less code. Kafka is closing the gap, though. Share groups became production-ready in Kafka 4.2. Several consumers can read one partition and accept or reject each record, but you give up ordering, which is the same trade RabbitMQ makes.

## Where each one sits
<!-- show: diagram 3 -->
**Maya:** This chart puts the two ideas on axes. Left to right is how much routing the broker does. Bottom to top is whether messages are deleted on consume or kept for replay.

**Arjun:** Kafka is top left: simple routing, lots of replay. RabbitMQ is bottom right.

**Maya:** And SQS is the simple corner: one queue, no routing, no replay. One update to the old story, though. RabbitMQ streams are an append-only replicated log with offsets, so the claim that RabbitMQ can't replay isn't true anymore. Streams would plot up near Pulsar.

## How to decide
<!-- show: diagram 4 -->
**Arjun:** So how would you decide for our order service?

**Maya:** Ask the first question on this chart: do we need to replay history, or have many independent teams read the same events? Order events usually do. Analytics, search and notifications all want them, and backfilling a new service is common. That points to Kafka.

**Arjun:** But the email sending and invoice generation are really jobs.

**Maya:** Then those are a good fit for RabbitMQ: per-message retries, a dead-letter queue, maybe priorities. Running both is common and not a smell. Kafka as the event backbone, RabbitMQ for task queues. And if you're on AWS and just need a simple queue, SQS means no broker to run at all.

## What to remember
<!-- show: points -->
- Kafka: a shared history that many readers replay
- RabbitMQ: a list of jobs, routed, acked and retried
- Either way, consumers must be idempotent
- Neither gives exactly-once side effects outside the broker
**Arjun:** Last thing. Kafka has exactly-once, so I don't need idempotent consumers, right?

**Maya:** Careful. Kafka transactions make read, process and write atomic inside Kafka. The moment you write to a database or call a payment API, you're back to at-least-once delivery. Both brokers can redeliver, so every consumer should be idempotent, and the transactional outbox keeps the database and the broker in step.

**Arjun:** History you re-read, or jobs you hand out. That's the question.

**Maya:** That's the question. The patterns linked on the main page, like competing consumers, per-key ordering and the dead-letter queue, show each piece in Go.
