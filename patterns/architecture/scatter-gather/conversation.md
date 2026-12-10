# Scatter-Gather

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the scatter-gather pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The slow search page
<!-- show: title -->
**Arjun:** Maya, our search page is getting slower every month. The index is split across shards, and the handler calls them one after another. Last week one shard had a bad disk and the whole page hung until the load balancer gave up.

**Maya:** Two problems in one. Calling shards in sequence makes your latency the sum of every shard's latency. And even if you call them all in parallel but wait for every reply, your latency becomes the maximum. One slow or dead shard still decides how fast you respond.

**Arjun:** So parallel isn't enough on its own.

**Maya:** Right. You need parallel calls plus a rule for when to stop waiting. That combination is scatter-gather.

## Scatter, then gather until the deadline
<!-- show: diagram 1 -->
**Maya:** Here's the picture. The query hits a scatter step, which sends the request to all four shards at once. Shard A answers in ten milliseconds, shard B in thirty. Shard D returns an error. Shard C is overloaded and hasn't answered yet.

**Arjun:** And the gather box says until deadline one hundred milliseconds.

**Maya:** Exactly. The gatherer collects replies until everyone has answered, or enough have answered, or the deadline passes. At one hundred milliseconds it stops, cancels shard C, which is that dotted line, and returns a partial result. Crucially, it also says what's missing: shard C was too slow, shard D failed.

**Arjun:** So the caller gets two good answers and an honest list of the gaps.

**Maya:** Yes, and the caller decides whether partial is good enough to show. A search page usually says yes.

## Why the tail always finds you
<!-- show: points -->
- Fan-out multiplies the chance that some source is slow
- 100 shards at 1 per cent slow each: about 63 per cent of queries hit one
- Deadlines, partial results and hedged requests go together
**Arjun:** Is one slow shard really that common? Our shards are healthy most of the time.

**Maya:** Each one is. But the odds compound. The README works through it: with one hundred shards that each have a one per cent chance of being slow, about sixty three per cent of queries hit at least one slow shard. As fan-out grows, the chance that some source is slow approaches certainty.

**Arjun:** So waiting for all of them means most queries wait for the worst one.

**Maya:** That's why deadlines and partial results are not optional extras here. Hedged requests, where you duplicate a slow call, are the natural companion.

## What the Go demo does
<!-- show: points -->
- Gather is generic over the result type
- One context with the timeout, one deferred cancel for all fetches
- Result channel buffered for every source, so no goroutine leaks
- Need lets you return early after the first k successes
**Arjun:** Walk me through the repo's code.

**Maya:** The core is a generic function called Gather. You pass a context, a list of sources, and options with a timeout and a field called Need. It derives one context with the timeout, and a single deferred cancel aborts every outstanding fetch the moment Gather returns.

**Arjun:** What stops a late shard from leaking a goroutine?

**Maya:** Each source runs in its own goroutine and sends to a channel buffered for every source. So a straggler that finishes late can always send and exit. There's a test named stragglers are cancelled and don't leak that checks exactly this.

**Arjun:** And the example program?

**Maya:** It starts four local HTTP shards. Shard A takes ten milliseconds, B takes thirty, C takes four hundred, and D returns a disk error. The query still answers inside its one hundred millisecond budget with hits from A and B, and reports C as missing and D as failed.

## Missing versus failed
<!-- show: points -->
- Missing: the source was cut off by our deadline
- Failed: the source returned a real error
- safeFetch turns a panic or nil source into an error
- Results are sorted so output is deterministic
**Arjun:** Why separate missing from failed? Either way I didn't get the data.

**Maya:** Because they mean different things operationally. If a source aborted because of our own deadline, that's a context error, and Gather reports it as missing. A real error from the source is failed. Missing suggests your deadline is too tight or the shard is overloaded. Failed suggests something is broken.

**Arjun:** What about a source that panics?

**Maya:** A helper called safe fetch turns a panicking or nil source into an error, so one bad source can't crash the whole request. And there's a subtle detail in the gather loop. Go's select picks randomly among ready cases, so on deadline it drains results that were already waiting, instead of throwing away answers that arrived just in time.

## The costs
<!-- show: points -->
- Answers may be incomplete, so UIs must handle gaps
- Backend load multiplies by the fan-out width
- Sources must honour cancellation or they keep working
- The deadline trades completeness against speed
**Arjun:** This sounds great. What's the catch?

**Maya:** A few. Answers may be incomplete, so your callers and your UI have to handle that gracefully. Load on the backends is multiplied by the fan-out width: one user query becomes four, or a hundred, backend calls.

**Arjun:** And cancelled work?

**Maya:** Wasted. Worse, if a source ignores cancellation, it keeps running after you've moved on. In the demo, the shard handler watches the request context and returns early when the gatherer gives up. Your real backends need to do the same.

**Arjun:** How do I pick the deadline?

**Maya:** That's the hard trade-off. Too short and you lose good answers. Too long and you're back to waiting on the tail.

## When not to use it
<!-- show: points -->
- Good: sharded search, federated queries, price aggregation
- Bad: bank balances, checkout totals, anything that must be complete
- Bad: sources that depend on each other's output
**Arjun:** So should every fan-out call work like this?

**Maya:** No. Use it when a partial answer has value: sharded search, federated queries, price and availability from several suppliers. Avoid it when the answer is meaningless unless complete. A bank balance missing one account isn't a partial answer, it's a wrong answer. Same for a checkout total.

**Arjun:** What do I do there instead?

**Maya:** Fail fast, or use an aggregate that waits for all parts, like the API gateway aggregation pattern. And if one source needs another's output, they aren't independent, so scatter-gather doesn't fit at all.

## What to remember
<!-- show: points -->
- Scatter to all sources at once, gather until a deadline
- Return partial results with explicit Missing and Failed lists
- Cancel stragglers, and make sure sources honour it
- Never use it where an incomplete answer is a wrong answer
**Arjun:** Let me summarise. Call everyone in parallel, stop at a deadline, return what came back, and be honest about what didn't.

**Maya:** That's it. Elasticsearch does exactly this: it queries every shard, and its responses report failed shards and a timed out flag with partial results.

**Arjun:** And the one hundred shard math is why the deadline isn't optional.

**Maya:** Exactly. At scale, something is always slow. Scatter-gather makes sure that something doesn't decide your latency.
