# Scenario: Payment Deducted, but No Order

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the charged but no order scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## Charged, but no order
<!-- show: title -->
**Arjun:** Maya, support is drowning in "I was charged but have no order" tickets. Some customers were charged twice for one basket. And fulfilment shipped an order that doesn't exist in our database, while some confirmed orders never shipped at all.

**Maya:** That's a lot of different symptoms. When do the tickets cluster?

**Arjun:** Around payment provider latency spikes, and around order service restarts. A few deploys that week killed pods mid-checkout.

**Maya:** Then let's start with how checkout works today. I suspect one request handler doing four things and assuming they either all happen or none do.

## How checkout fails
<!-- show: points -->
- Four steps in one handler: create, reserve, charge, confirm
- The payment provider slows; responses arrive after the 3 second timeout
- The handler says "payment failed", but the card was charged
- Pressing Pay again creates a second order and a second charge
**Arjun:** That's exactly it. Create the order, reserve stock, charge the card, confirm the order, all in one handler, with a synchronous payment call and a three second timeout.

**Maya:** So when the provider slowed down, charges still went through, but some responses arrived after your timeout. The handler treated the timeout as a failure and showed "payment failed, please try again".

**Arjun:** And the customer had already been charged. Some filed chargebacks. Others pressed Pay again, got charged a second time, and this time got an order.

## Root causes one and two
<!-- show: points -->
- A timeout means unknown, not failed
- Checkout progress lived only on the handler's stack
- A crash after the charge leaves nothing to finish or undo it
- Orders stuck pending forever, with stock still reserved
**Maya:** The first root cause is simple to say and easy to get wrong: a timeout is not a failure. When the charge times out, the charge may or may not have happened. Treating it as failed, with nothing to reconcile or undo, leaves money taken and no order.

**Arjun:** And the crashes?

**Maya:** The second root cause. The checkout's progress lived only in the handler's stack. If the pod dies after charging, nothing knows a half-finished checkout exists. Nothing finishes it, nothing undoes it. That's also why you have orders stuck pending forever with their stock still reserved.

## Root causes three and four
<!-- show: points -->
- Every press of Pay is a brand new charge request
- The provider can't tell a retry from a second purchase
- The confirmed event is published inside the transaction, before commit
- Aborted commits orphan events; failed publishes lose them
**Arjun:** And the double charges?

**Maya:** Third root cause: the payment call isn't idempotent. Every press of Pay is a new request, a new order and a new charge. The provider has no way to tell a retry from a second purchase.

**Arjun:** That leaves the fulfilment mismatch.

**Maya:** A dual write. The handler publishes "order confirmed" from inside the database transaction and then commits. If the commit aborts, the event is already out, so fulfilment ships an order that doesn't exist. If the publish fails, the error is logged and the order commits anyway, so it never ships.

## The fix: saga, idempotency key, outbox
<!-- show: points -->
- Orchestrated saga with a compensation per step
- Persist saga progress after every step and resume after a crash
- Charge with an idempotency key, retry timeouts with the same key
- Write the order and its event in one transaction; a relay publishes
**Arjun:** Four root causes. Do we need four fixes?

**Maya:** Three patterns cover them. Run checkout as an orchestrated saga, with a compensation for each step: cancel the order, release the stock, refund. Persist the saga's progress after every step, so a crash delays a checkout instead of losing it. A customer's retry, or a recovery sweep, resumes it.

**Arjun:** And the charge?

**Maya:** Charge with an idempotency key derived from the checkout, and retry timeouts with the same key. Retries, re-presses and resumes all get the original charge back. Finally, a transactional outbox: write the order and its confirmed event in the same transaction, and let a relay publish it. The event exists if and only if the order committed.

## Two subtle details
<!-- show: points -->
- The refund hangs on an assign payment key step just before the charge
- A timed-out charge didn't complete, but may have taken money
- The charge is the pivot: after it, retry forward, don't refund
**Arjun:** Here's my pushback. A saga only compensates steps that succeeded. If the charge timed out, the orchestrator thinks it failed, so it never refunds it. Aren't we back to charged with no order?

**Maya:** Good catch, and that's the first subtle detail. The refund isn't attached to the charge. It's attached to a separate step called assign payment key, which runs just before the charge and always succeeds. If anything after it fails, the saga refunds whatever was charged under that key, and does nothing if nothing was.

**Arjun:** And the second detail?

**Maya:** Once the card is charged, the saga goes forward. The charge is the pivot. If the confirm transaction aborts, it's retried, not compensated, because refunding a good payment over a transient database error would be worse than retrying.

## What the Go simulation shows
<!-- show: points -->
- Five hundred checkouts with identical injected faults in both runs
- Broken: 87 checkouts break the invariant, 38 double charges
- Fixed: zero broken, 26 crashed sagas resumed, 62 charges replayed
- Fixed confirms 474 orders against broken's 450
**Arjun:** How does the repo prove this works?

**Maya:** Both runs replay the same five hundred checkouts with the same faults: payment timeouts after charging, payment outages, crashes, broker outages, aborted commits and declined cards. It's single-threaded on a simulated clock, and the payment service always charges before the response is lost, which is the dangerous case. A crash is a panic after a step's effect but before it's persisted.

**Arjun:** And the results?

**Maya:** Broken: eighty-seven checkouts break the invariant, thirty charged with no order, thirty-eight charged more than once, and ninety-seven orders stuck pending. Fixed: zero. All twenty-six crashed sagas are resumed, sixty-two charges are answered from the idempotency store, and it confirms twenty-four more orders, because it finishes checkouts that broken gave up on.

## The costs
<!-- show: points -->
- Customers in a payment outage see a charge, then a refund, no order
- Clean checkouts pay 13 milliseconds to persist the saga row
- The slowest checkout takes 9.7 seconds against broken's 3
- Fulfilment hears about orders about a second later
**Arjun:** What does the fix cost the customer?

**Maya:** The eight customers caught in a payment outage see a charge and then a refund, with no order. Better than broken, but they still have to check out again. A clean checkout pays thirteen milliseconds for persisting the saga row. And a timed-out charge is retried twice more instead of failing at once, so the slowest checkout takes nine point seven seconds instead of three.

**Arjun:** So why not just make the payment timeout longer?

**Maya:** It narrows the window but never closes it. Something still times out eventually, and a crash doesn't care about timeouts. An ambiguous outcome must be resolved by retrying with the same key, or looking the charge up by key. Never by guessing "failed".

## What to remember
<!-- show: points -->
- A timeout means unknown: resolve it with the same key, never guess
- Persist saga progress so a crash delays checkout instead of losing it
- Hang the refund on a step before the charge; retry forward after it
- Publish events through an outbox, never inside the transaction
**Arjun:** So: timeouts are unknowns, progress must survive a crash, every charge carries a key, and events go through the outbox.

**Maya:** That's it. And if the customer presses Pay while the first attempt is still running, the checkout ID finds the saga in progress. It waits for the result or says "still processing". It must never start a second saga.
