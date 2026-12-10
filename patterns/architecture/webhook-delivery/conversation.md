# Webhook Delivery

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the webhook delivery pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The double credit
<!-- show: title -->
**Arjun:** Maya, a merchant complained that one payment showed up twice in their system. Our webhook code just does a POST to their URL when a payment succeeds, and retries if it fails. What went wrong?

**Maya:** Probably the classic one: their server processed the event, but the two hundred got lost on the way back. You saw a failure, retried, and they processed it again. Customer servers are on the public internet, run by someone else, and often down, slow or misconfigured.

**Arjun:** So I should stop retrying?

**Maya:** No. You retry, and the receiver deduplicates. Webhooks are a contract with two halves, and both sides have jobs.

## Two questions every receiver asks
<!-- show: points -->
- Did this really come from you? Sign it.
- Is it fresh? Check the timestamp.
- Have I handled it already? Dedup by event ID.
- Return 2xx only after the event is safely handled
**Arjun:** What does the receiver need to know?

**Maya:** Two things. Did this really come from you? And have I already handled this? Without answers, anyone can forge a payment succeeded event, and an attacker who captures one real request could replay it forever.

**Arjun:** So signatures handle the first question.

**Maya:** Right. The sender signs each payload with a shared secret, an HMAC over the event ID, the timestamp and the body. The receiver verifies it in constant time, rejects timestamps outside a tolerance window, deduplicates by event ID, and returns success only after the event is safely handled.

## One delivery, start to finish
<!-- show: diagram 1 -->
**Maya:** Let's walk the diagram. The sender POSTs event one, with a webhook ID header and a signature header holding a timestamp and the HMAC. The receiver's database is down, so it returns five hundred and releases its claim on the event.

**Arjun:** Then the sender backs off.

**Maya:** It sleeps base times two to the n, jittered. Then it POSTs again, re-signed with a fresh timestamp. This time the receiver verifies the HMAC, checks that the timestamp is within five minutes of now, claims event one, processes it, and returns two hundred.

**Arjun:** And the duplicate at the bottom?

**Maya:** That's the lost acknowledgement case, your merchant's bug. The sender delivers event one again. The receiver sees it's already done, returns two hundred, and doesn't reprocess it. At-least-once delivery plus dedup gives you effectively-once processing.

## Retry rules for the sender
<!-- show: points -->
- Retry on network errors, 5xx, 408 and 429
- Other 4xx are permanent: stop
- Capped exponential backoff with full jitter
- Honour Retry-After, but cap it at the max delay
**Arjun:** Should the sender retry on every error?

**Maya:** No. Retry on network errors, any five hundred class status, four oh eight timeouts, and four twenty nine rate limits. Other four hundred class responses are permanent failures, like a bad signature or a deleted endpoint, so stop.

**Arjun:** And the delay?

**Maya:** Capped exponential backoff with full jitter by default, so thousands of retries don't land in sync. If the receiver sends a Retry After header, the sender honours it, capped at the max delay. And it stops sleeping as soon as the context is cancelled.

## What the Go demo does
<!-- show: points -->
- The event ID is inside the signed content
- Verify accepts several secrets for key rotation
- Deliver re-signs every attempt with a fresh timestamp
- The receiver claims the ID before calling the handler
**Arjun:** What's interesting in the repo's code?

**Maya:** A few details that are easy to get wrong. Sign puts the event ID inside the signed content. If it didn't, an attacker could resend a captured body under a fresh ID and bypass dedup. Verify accepts several secrets, for key rotation, and compares with a constant time equality check.

**Arjun:** Why re-sign every attempt?

**Maya:** Because retries can be sent long after the first attempt. With the original timestamp, any retry after the tolerance window would always be rejected. On the receiver, ServeHTTP limits the body to one mebibyte, verifies it, and claims the ID before calling the handler. A concurrent duplicate gets a five oh three with Retry After one second.

**Arjun:** And the example?

**Maya:** It delivers while the receiver fails twice, succeeds on the third attempt, and credits the merchant once. A redelivery gets two hundred without calling the handler. A forged signature and a request replayed ten minutes later are both rejected with four hundred.

## Dedup pitfalls
<!-- show: points -->
- Release the claim if the handler fails, so retries can succeed
- Keep IDs longer than the sender's whole retry window
- Timestamps do not catch late duplicates: retries are re-signed
- In production, store dedup in the same transaction as the effect
**Arjun:** What if the handler fails after claiming the ID?

**Maya:** The receiver releases the claim, so the sender's retry can process the event. Otherwise one failure would block that event forever. There's a test that fires eight simultaneous deliveries of one ID and checks the handler runs exactly once.

**Arjun:** How long do I keep processed IDs?

**Maya:** Longer than the sender's whole retry window. People assume the timestamp check catches late duplicates, but retries carry fresh timestamps, so it doesn't. And in production the dedup set lives in a database, ideally written in the same transaction as the side effect. An in-memory map forgets everything on restart.

## Costs and alternatives
<!-- show: points -->
- You own a retry queue for thousands of unreliable endpoints
- Shared secrets must be distributed, stored and rotated
- No ordering guarantee: receivers must handle out-of-order events
- Internal events belong on a message broker instead
**Arjun:** What's the price of all this on our side?

**Maya:** You own a retry queue for thousands of unreliable endpoints. Deliver from a queue, not the request path, isolate slow endpoints with per-endpoint concurrency limits, and disable endpoints that fail for days. Secrets must be distributed, stored and rotated. Clocks need to be reasonably in sync. And ordering isn't guaranteed, so receivers must cope with out-of-order events.

**Arjun:** How tight should the timestamp tolerance be?

**Maya:** It's a balance. Too loose and a captured request stays replayable for longer. Too tight and you reject legitimate slow deliveries, or receivers whose clocks drift a little. The demo uses five minutes, which is also Stripe's default. Because the sender re-signs each attempt, even a retry hours later arrives with a fresh timestamp.

**Arjun:** Should we use webhooks between our own services too?

**Maya:** No. Internally, a message broker gives you durability, ordering and replay. And if a customer can't expose a public HTTPS endpoint, offer an events API they can poll.

## What to remember
<!-- show: points -->
- Sign the ID, timestamp and body; verify in constant time
- Retry transient failures with jittered backoff, re-signing each time
- Receivers dedup by ID and release the claim on failure
- At-least-once plus dedup equals effectively-once
**Arjun:** Let me summarise. The sender signs and retries. The receiver verifies, checks freshness, and dedups by ID. Lost acknowledgements are normal, so the receiver must expect duplicates.

**Maya:** Exactly. Stripe's signature header carries a timestamp and a v1 HMAC with a five minute default tolerance, and Standard Webhooks signs the ID, timestamp and body, just like this code.

**Arjun:** So our merchant's double credit was really a missing dedup on their side, and missing guidance on ours.

**Maya:** Right. Document the contract, and give receivers the event ID to dedup on.
