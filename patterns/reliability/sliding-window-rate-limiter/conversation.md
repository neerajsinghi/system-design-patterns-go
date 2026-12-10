# Sliding Window Rate Limiter

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the sliding window rate limiter pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Double the quota in one second
<!-- show: title -->
**Arjun:** Maya, our login endpoint allows five attempts per fifteen minutes, and our public API allows a hundred calls per minute per key. Security just showed me a client sending a hundred requests at fifty-nine seconds past the minute, and another hundred one second later. Both batches were allowed. How?

**Maya:** You're using a fixed window: a counter that resets at the top of every minute. That has a hole. A client can send the full quota just before the reset and the full quota again just after. That's twice the limit inside one second, and every request is technically within quota.

**Arjun:** So the window itself is the problem.

**Maya:** Its fixed edges are. The fix is a window that slides with the current time, so that any stretch of one minute contains at most the limit, wherever you start measuring.

## Two ways to slide
<!-- show: points -->
- Sliding log: store the timestamp of every accepted request
- Drop entries older than the window, allow while fewer than the limit
- Sliding counter: keep only the current and previous window counts
- Estimate the overlap: exact versus constant memory
**Arjun:** How do you count over a window that keeps moving?

**Maya:** Two standard ways. The sliding log remembers the timestamp of every accepted request. On each new request, drop the timestamps older than the window, count what's left, and allow if it's below the limit. It's exact.

**Arjun:** But for a limit of a thousand per hour, that's a thousand timestamps per key.

**Maya:** Exactly, memory grows with the limit. So the second way, the sliding window counter, keeps just two numbers: the count for the current fixed window and the count for the previous one. Then it estimates how many of the previous window's requests still fall inside the sliding window.

## How the counter estimates
<!-- show: diagram 1 -->
**Maya:** The diagram shows the estimate. The previous fixed window had ten requests. The current one has three so far, and we're a quarter of the way into it. So the sliding window still overlaps three quarters of the previous window.

**Arjun:** So you count three quarters of the ten.

**Maya:** Right. Ten times one minus a quarter, plus three, gives ten and a half. Then we ask: is the estimate plus one at or below the limit? If yes, allow it and add one to the current count. If no, reject with a four twenty-nine and a retry after header.

**Arjun:** But that assumes the ten requests were spread evenly across the previous minute. What if they all came in the last second?

**Maya:** Then the estimate is off, and that's the trade. It's approximate, with a small bounded error, but it uses two integers and a timestamp per key. That's why it's popular in large-scale and Redis-backed limiters.

**Arjun:** And the retry after header on that path is a guess too?

**Maya:** Yes. The log knows exactly which timestamp must expire next, so its retry after is exact. The counter only knows totals, so its retry after is an estimate. For most clients that's fine. They just need a sensible hint about when to come back.

## What the Go demo does
<!-- show: points -->
- Quota of ten per minute, attacked at 12:00:59 and 12:01:01
- Fixed window allows twenty requests within two seconds
- Sliding log and sliding counter both allow only ten
- Retry after: fifteen seconds when checked forty-five seconds after a burst
**Arjun:** What does the example in the repo show?

**Maya:** It recreates your attack with a quota of ten per minute. Ten requests at fifty-nine seconds past noon, ten more two seconds later. The fixed window resets at the minute and allows all twenty. The sliding log and the sliding counter both still see the first ten and allow none of the second batch.

**Arjun:** And the retry after value?

**Maya:** The log can compute it exactly. Its Retry After method finds the oldest timestamp that must expire before a new request fits. After a full burst, checked forty-five seconds later, it returns fifteen seconds, which is precisely when the first slot frees up.

## Inside the two types
<!-- show: points -->
- Log evict trims the oldest timestamps, stored oldest first
- Counter roll shifts current into previous after one window
- After a longer silence, both counts reset to zero
- A limit of zero or less denies everything
**Arjun:** How is the code organised?

**Maya:** There are two types, Log and Counter. Log's Allow calls evict, which trims timestamps at or before now minus the window. Because they're stored oldest first, that's just cutting a prefix. Then it appends if there's room, so memory never exceeds the limit.

**Arjun:** And Counter?

**Maya:** Counter's roll method shifts the current count into the previous slot once exactly one window has passed, and zeroes both after a longer silence. Then estimate applies the overlap weight. Both take an injected clock for tests, treat a limit of zero or less as deny everything, and default a bad window to one second instead of panicking.

## Running it across many servers
<!-- show: points -->
- In-memory limits are per process
- The counter maps onto two Redis keys with increment and expiry
- The log maps onto a Redis sorted set
**Arjun:** We have twelve API servers. Do these work across all of them?

**Maya:** Not in memory. Distributed enforcement needs shared state. The counter maps neatly onto two Redis keys, one per fixed window, incremented and given an expiry. The log maps onto a sorted set: add the timestamp, remove everything older than the window by score, then count.

**Arjun:** Which would you pick for the API quota?

**Maya:** For a hundred per minute across many keys, the counter. Constant memory and two cheap commands. For five login attempts, the log is fine: five timestamps per user is nothing, and exactness matters more there. Cloudflare's engineering blog describes using the counter approximation at scale.

## How it compares
<!-- show: points -->
- Stricter than a token bucket for quota semantics
- Doesn't smooth traffic: a leaky bucket does
- Good for user quotas, login attempts, OTP sends and billing tiers
- For protecting your own capacity, use load shedding
**Arjun:** Why not just use a token bucket for quotas?

**Maya:** A token bucket gives a rate plus a burst, which suits traffic but makes quotas fuzzy. When the contract says a thousand calls per hour, a sliding window enforces exactly that. But neither smooths traffic. Ten requests can still arrive in one millisecond. For smoothing, use a leaky bucket.

**Arjun:** And is it overload protection?

**Maya:** No. It's about fairness and contracts: user-visible quotas, abuse prevention like login attempts and OTP sends, and billing tiers. To protect your own capacity under load, use load shedding.

## What to remember
<!-- show: points -->
- Fixed windows let a client send double the quota across the reset
- A sliding log is exact but stores one timestamp per request
- A sliding counter is approximate but needs only two counts
- Return a retry after value with every rejection
**Arjun:** So: fixed windows have a seam you can burst across. The log closes it exactly, the counter closes it approximately with almost no memory.

**Maya:** That's it. And always tell rejected clients when to come back. A good retry after header turns a frustrated client hammering your API into one that waits politely.
