# Saga (Choreography)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the choreographed saga pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, placing an order now touches three services: orders, payments and inventory. Each has its own database. Yesterday a customer got charged for a keyboard we didn't have in stock, and nobody refunded them. How do I make that whole thing atomic?

**Maya:** You can't, not in the database sense. There's no global transaction across three separate databases. What you can do is run a saga: a chain of local transactions, where each step that already did work knows how to undo it if a later step fails.

**Arjun:** I've heard of sagas with an orchestrator. Do I need a central service that drives the whole flow?

**Maya:** That's one style. Today let's talk about the other one, choreography. Nobody is in charge. Each service listens for the events it cares about, does its local work, and shouts the outcome. A failure is just another event.

## The event chain
<!-- show: points -->
- Order created: payment charges, then says completed or failed
- Payment completed: inventory reserves, then says reserved or failed
- Inventory reserved: the order service confirms the order
- Inventory failed: payment refunds, which is the compensation
- Payment failed or refunded: the order service cancels the order
**Arjun:** So walk me through the happy path. Who starts it?

**Maya:** The order service writes a pending order and publishes Order Created. Payment is subscribed to that, charges the customer, and publishes Payment Completed. Inventory is subscribed to that, reserves the item, and publishes Inventory Reserved. Finally the order service hears that and confirms the order.

**Arjun:** And nobody calls anybody directly?

**Maya:** Right. Every event carries all the data the next step needs: the customer, the item, the amount. So inventory never has to ask payment for anything. That's what keeps the services loosely coupled.

## A failure, step by step
<!-- show: diagram 1 -->
**Maya:** This diagram is exactly your keyboard incident. Order two is created and goes on the bus. Payment hears it and charges sixty. Inventory hears Payment Completed, but the keyboard is out of stock, so it publishes Inventory Failed.

**Arjun:** And then payment notices on its own?

**Maya:** Yes. Payment is subscribed to Inventory Failed. It runs its compensation, a refund, and publishes Payment Refunded. The order service hears that and moves order two to cancelled, then publishes Order Cancelled. Notice there is no coordinator in this picture, just services reacting to the bus.

**Arjun:** But for a moment, the customer's money really is gone.

**Maya:** It is, and that's a property of every saga: there is no isolation. Between the charge and the refund, someone could see the money missing. That's why the order sits in a pending state the whole time, so nothing else acts on it until it reaches a final state.

## Duplicates and idempotency
<!-- show: points -->
- Real brokers deliver at least once, so events can arrive twice
- Payment records which orders it already decided
- A duplicate refund event must not refund twice
- An order leaves pending exactly once
**Arjun:** Our broker redelivers sometimes. What if payment gets Order Created twice? Do we charge twice?

**Maya:** Only if the handler is naive. Every handler has to be idempotent. Payment keeps per-order state: a record of which orders it has already decided, and how much it charged each one. A second Order Created for the same order is simply ignored.

**Arjun:** Same for the refund?

**Maya:** Same idea. A duplicate Inventory Failed finds nothing left to refund, so it does nothing. And the order service only moves an order out of pending once. A late or repeated event that finds the order already confirmed or cancelled just gets dropped.

## What the Go demo does
<!-- show: points -->
- Bus is an in-process queue drained by Run Until Idle
- New Bus with duplicate set to true delivers every event twice
- New System wires the order, payment and inventory services
- Two orders compete for one keyboard; the second gets refunded
**Arjun:** How does the repo's code show this?

**Maya:** There's a Bus type. Publish puts an event on an in-memory queue, and Run Until Idle delivers events, including the ones handlers publish, until the queue is empty. It takes a maximum delivery count, which guards against accidental event loops.

**Arjun:** And the services?

**Maya:** New System builds an Order Service, a Payment Service and an Inventory Service and subscribes each to its events. The example gives alice and bob a hundred each and one keyboard in stock. Both order it for sixty. Alice's order confirms. Bob's is charged, the stock check fails, he gets refunded, and his order is cancelled.

**Arjun:** And the duplicates?

**Maya:** The example turns on duplicate delivery, so every event is delivered twice. The log shows twice as many deliveries as events, yet every balance and the stock count are correct. That's idempotency doing its job.

## The catches
<!-- show: points -->
- The flow is implicit, spread across many subscriptions
- Event cycles between services can creep in
- No isolation: others can see intermediate state
- Real systems need a durable broker, an outbox and timeouts
**Arjun:** This sounds great. Why would anyone use an orchestrator instead?

**Maya:** Because the flow is implicit. There's no single place that says what the process is. It lives in the subscriptions across several codebases, so it's hard to see, hard to test end to end, and hard to change. Beyond a handful of steps, orchestration is usually easier to maintain.

**Arjun:** What else bites people?

**Maya:** Cyclic dependencies between events, which can turn into loops. And the demo simplifies a lot. A real system uses a durable broker, publishes each event through a transactional outbox in the same transaction as the state change, handles out of order delivery, and tracks timeouts. What happens if Payment Completed never arrives?

## When to choose it
<!-- show: points -->
- Good for short flows across a few autonomous teams
- Loose coupling matters more than central visibility
- Prefer orchestration for many steps, branches or timeouts
- Prefer orchestration if you must answer: where is order 42?
**Arjun:** So when do I actually pick choreography?

**Maya:** For short flows between a few autonomous services, often owned by different teams, where loose coupling matters more than seeing everything in one place. Event-driven systems on Kafka, RabbitMQ or Amazon EventBridge do this all the time.

**Arjun:** And if support asks me where order forty two is in the process?

**Maya:** Then that's your signal to use orchestration. If someone needs that answer quickly, or the flow has many steps, branches or timeouts, a central orchestrator makes it visible.

## What to remember
<!-- show: points -->
- Each service runs a local transaction and publishes an event
- Failures are events; earlier services compensate themselves
- Every handler must be idempotent
- Keep the flow short, or switch to orchestration
**Arjun:** Let me sum it up. No boss. Each service does its local work and publishes the outcome. When something fails, the services that already did work hear about it and undo their own part.

**Maya:** Yes. And because brokers redeliver, every handler has to be safe to run twice. Keep orders in a pending state so nobody trusts the in-between data.

**Arjun:** And the moment the flow gets long or someone needs to see it all at once, I reach for orchestration.

**Maya:** Exactly. The related patterns on the main page, like the transactional outbox and the idempotency key, fill in the pieces a production version needs.
