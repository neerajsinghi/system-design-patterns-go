# Idempotent Consumer (Inbox)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the idempotent consumer pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The double credit
<!-- show: title -->
**Arjun:** Maya, a customer got a fifty rupee deposit credited twice. Our consumer reads payment events from Kafka and updates balances. We didn't change anything. How does one event turn into two credits?

**Maya:** Because brokers promise at-least-once delivery, which is a polite way of saying duplicates will happen. They come from three places. The producer, the consumer, and the platform itself. Your consumer has to be idempotent, so processing a message twice has the same effect as processing it once.

**Arjun:** Walk me through the three places.

**Maya:** The producer sends a message, the broker stores it, and the ack is lost on the way back. The producer can't tell that from a lost request, so it resends, and now the log holds it twice. The consumer does two writes: the side effect and the offset commit, and a crash between them leaves them out of step. And the platform: a rebalance or an offset reset replays messages that were already processed.

## Commit before or after?
<!-- show: points -->
- Commit offset, then apply: a crash loses the message
- Apply, then commit offset: a crash duplicates the effect
- Neither is acceptable for payments or chat
- Fix: commit after, and make the effect idempotent
**Arjun:** Can't I just pick the right order for those two writes?

**Maya:** Both orders fail. Commit the offset first, then apply the effect, and a crash in between means the log says done but the effect never ran. That's a lost message, at most once. Apply the effect first, then commit, and a crash means the message is redelivered and applied again. That's your double credit.

**Arjun:** So I'm choosing between losing a deposit and crediting it twice.

**Maya:** Unless you change the game. Commit after processing, so nothing is lost, and make processing safe to repeat.

## The inbox
<!-- show: points -->
- Producer assigns a unique ID before the first attempt
- Retries reuse the same ID: it names the message
- One transaction: apply the effect and insert the ID
- ID already in the inbox: the transaction does nothing
**Maya:** Three steps. First, the producer assigns each message a unique ID before the first attempt and reuses it on every retry. The ID identifies the message, not the delivery. Second, the consumer commits offsets after processing. Third, processing is one local transaction that applies the effect and inserts the message ID into an inbox table, with the ID as primary key.

**Arjun:** And if the ID is already there?

**Maya:** The transaction does nothing. Because the effect and the inbox row commit together, there's no moment where one exists without the other. After any crash, a redelivery either finds the ID and skips, or doesn't find it, which means the effect never happened, so it applies it. That's effectively once processing on top of at-least-once delivery.

## A crash and a retransmit
<!-- show: diagram 1 -->
**Maya:** The diagram has both kinds of duplicate. The producer appends message p seven, plus fifty. The ack is lost, so it appends p seven again. Now offsets twelve and thirteen both hold p seven.

**Arjun:** Then the consumer reads offset twelve.

**Maya:** It begins a transaction, checks the inbox, doesn't find p seven, adds fifty to the balance, inserts p seven into the inbox, and commits. Then it crashes before committing its offset. On restart, the committed offset is still twelve, so offset twelve is redelivered.

**Arjun:** And this time the inbox has p seven.

**Maya:** So it skips and commits. Then offset thirteen arrives, which is the producer's retransmit. Same ID, so it skips again. One deposit, credited once, despite a consumer crash and a producer retry.

## The dedup window
<!-- show: points -->
- The inbox is pruned after a dedup window
- A duplicate older than the window is applied again
- The window must exceed the worst redelivery delay
- Never generate a new ID per attempt
**Arjun:** Doesn't the inbox table grow forever?

**Maya:** It would, so IDs are pruned after a dedup window. The catch is that a duplicate arriving after its ID was pruned looks new and is applied again. So the window must be longer than the longest delay a duplicate can have: the producer's retry budget, consumer lag, and the longest outage you'd replay after.

**Arjun:** And the most common mistake?

**Maya:** Producers generating a new ID on each attempt. That defeats the whole scheme, because every retry looks like a different message. Also, dedup says nothing about order. A retransmit can land after newer messages for the same key.

## What the Go demo does
<!-- show: points -->
- Log: partitions, offsets, commits, and no dedup
- Store Apply: effect and inbox insert in one step
- Consumer strategies: commit before, commit after, inbox
- Injected crashes at four points, each firing once
**Arjun:** What does the repo build?

**Maya:** A partitioned Log that hashes the key to a partition and does no deduplication. A Store whose Apply runs a handler against a transaction and commits the balance writes and the inbox ID together. A Consumer with three strategies: commit before, commit after, and inbox. Crashes are injected at points like before effect or before commit, and the consumer restarts from the committed offset.

**Arjun:** And the results?

**Maya:** A thousand payments, with lost acks and lost requests, give one thousand forty records, thirty-eight payments duplicated by the producer. With the same twenty-three crashes, commit before loses eight and duplicates thirty-six. Commit after loses none but duplicates forty-eight. The inbox gets all one thousand exactly once. Then it replays ten minutes of traffic: a twenty-four hour window skips all six hundred duplicates, but a five minute window lets three hundred through.

## Limits and alternatives
<!-- show: points -->
- Effect and inbox must share one transactional store
- External calls need the downstream idempotency key
- Already idempotent upserts may not need an inbox
- Kafka transactions are exactly-once only within Kafka
**Arjun:** What if the side effect is calling a payment gateway or sending an email?

**Maya:** Then the inbox isn't enough, because your database can't make that call atomic with the insert. Pass the message ID as the downstream system's idempotency key, or record the intent in the inbox transaction and let an outbox relay make the call.

**Arjun:** And when don't I need it?

**Maya:** When the effect is already idempotent, like setting a user's email or writing a file keyed by message ID. Version checks can also stand in. And remember, Kafka's idempotent producer drops retransmits, and its transactions give exactly once within Kafka. An external database still needs an inbox.

## What to remember
<!-- show: points -->
- At-least-once delivery means duplicates will happen
- Stable message IDs, assigned once by the producer
- Effect plus inbox insert in one local transaction
- Size the dedup window above worst-case redelivery
**Arjun:** So: accept duplicates, give every message a stable ID, commit offsets after processing, and apply the effect and the inbox insert in one transaction. Prune with a window longer than any realistic redelivery.

**Maya:** That's it. The inbox on the consumer side pairs naturally with the transactional outbox on the producer side, and together they make at-least-once delivery behave like exactly once.
