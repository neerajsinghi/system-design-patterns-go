# Idempotency Key

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the idempotency key pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The problem
<!-- show: title -->
**Arjun:** Maya, support escalated a customer who was charged twice for one order. Our logs show two charge requests a few seconds apart. The mobile app timed out on the first one and retried. But the first one actually worked.

**Maya:** That's the classic ambiguity. The server charged the card, but the response was lost: a timeout, a dropped connection, a crashed load balancer. The client can't tell never happened from happened but I didn't hear back.

**Arjun:** So should the app just not retry?

**Maya:** Then some orders never get paid. Retry and you may charge twice, don't retry and you may not charge at all. Retries, hedged requests and at-least-once message delivery all create this ambiguity. The fix is to make the retry safe.

## The idea
<!-- show: points -->
- The client generates one key per logical operation
- Every attempt sends the same key
- The server claims the key before doing any work
- It stores the response and replays it for repeats
**Arjun:** How do you make a charge safe to repeat?

**Maya:** The client generates a unique idempotency key per logical operation, like a UUID, or a natural key such as order dash forty two. Every attempt of that operation sends the same key. The server claims the key atomically before doing any work, executes the operation, stores the response under the key, and replays that stored response for any later request with the same key.

**Arjun:** One key per attempt, or per operation?

**Maya:** Per operation. That's the most common mistake. If the app generates a fresh key on every retry, the server sees two different operations and charges twice anyway.

**Arjun:** Why claim the key before doing the work, instead of after?

**Maya:** Because two attempts can arrive at almost the same moment. If both check first and claim later, both see nothing and both charge. Claiming atomically up front means exactly one of them wins the right to do the work.

## Walking through a lost response
<!-- show: diagram 1 -->
**Maya:** This diagram is your incident, fixed. The client posts to charges with the idempotency key order forty two. The server claims order forty two in the store, marked in progress. It charges the card, then saves the response for that key.

**Arjun:** And then the two oh one is lost.

**Maya:** Right, the crossed arrow. The client retries with the same key. This time the server looks up order forty two, finds it done, and checks that the request fingerprint matches. It replays the stored two oh one. No second charge.

**Arjun:** What's the fingerprint for?

**Maya:** To catch a key reused with a different request. If the same key arrives with a different amount, that's a client bug, and the server rejects it with a four twenty two instead of replaying the wrong answer.

## The edge cases
<!-- show: points -->
- A concurrent duplicate gets 409 Conflict
- Same key, different body: 422
- Any stored response is replayed, even a declined card
- An error releases the key so the client can retry
**Arjun:** What if the retry arrives while the first request is still running?

**Maya:** Then the key is claimed but in progress, and the duplicate gets a four oh nine conflict. The client waits and tries again, and by then there's a stored response to replay.

**Arjun:** And if the charge is declined? Do we replay a failure?

**Maya:** Yes. If the operation produced a response, whatever its status, including a four oh two for a declined card, it's stored and replayed. Stripe does the same, storing errors too. Only if the handler returns an actual error, meaning nothing durable happened, is the key released so the client can retry.

## What the Go demo does
<!-- show: points -->
- Store Do claims the key under a mutex, then runs the work
- Fingerprint hashes method, path and body with SHA-256
- Records expire after 24 hours; Sweep removes old ones
- Middleware wraps any http Handler and marks replays
**Arjun:** How does the repo build it?

**Maya:** Store dot Do takes a context, the key, a fingerprint and a function. Under one mutex it either finds a live record, which means replay, in progress or mismatch, or it inserts an in-progress record that claims the key. The function then runs outside the lock. Stored and replayed bodies are copied, so callers can't corrupt the record.

**Arjun:** And the fingerprint and expiry?

**Maya:** Fingerprint is a length-prefixed SHA-256 over method, path and body. Add the caller's identity in multi-tenant APIs. Records expire after a TTL, twenty four hours by default, and Sweep removes expired finished records but never in-progress ones. Middleware wraps any http handler, ignores safe methods, caps body size, and marks replays with an Idempotent Replayed header. The example replays exactly your incident: charge succeeds, response lost, retry replayed.

## The crash window
<!-- show: points -->
- A crash between charging and saving still double charges
- Save the record in the same transaction as the business write
- Or pass the key through to the downstream call
- Multiple replicas need a shared store
**Arjun:** Is there still any way to double charge?

**Maya:** Yes, one important gap. If the server crashes after charging but before saving the record, the retry charges again. The record and the side effect must commit together. Production systems save the idempotency record in the same database transaction as the business write, or pass the key through to the downstream call so it's idempotent too.

**Arjun:** And we run six API replicas.

**Maya:** Then this in-memory store won't do. Replicas need a shared store, like a SQL table with a unique key or Redis set if not exists. Also, an in-progress record left by a crashed server blocks the key until the TTL expires, so real systems add a shorter lock timeout and recovery points.

## When you need it
<!-- show: points -->
- Payments, order creation, sending messages, provisioning
- Not needed for a full PUT, a DELETE by ID, or set X to 5
- Consumers use the same idea: dedupe by message ID
- Storing responses costs space for the TTL window
**Arjun:** Should every endpoint take an idempotency key?

**Maya:** Every non-idempotent write that clients might retry: payments, order creation, sending messages, provisioning. Stripe's API, the IETF draft for the Idempotency Key header, and EC2's Client Token parameter all work this way.

**Arjun:** And where is it unnecessary?

**Maya:** Naturally idempotent operations. A put of a full resource, a delete by ID, or set X to five already give the same result when repeated. For message consumers, the same idea shows up as deduplication by message ID.

## What to remember
<!-- show: points -->
- One key per operation, reused on every retry
- Claim first, store the response, replay repeats
- Reject in-progress duplicates and mismatched bodies
- Commit the record with the side effect
**Arjun:** Let me sum it up. The client picks one key per operation and reuses it on every retry. The server claims it, stores the response, and replays it.

**Maya:** Yes. Conflicts for in-progress duplicates, a rejection for a key reused with a different body, and the record committed with the side effect.

**Arjun:** And a shared store once there's more than one instance.

**Maya:** Exactly. The retry with backoff and transactional outbox pages, linked from the main page, show the two halves this one connects.
