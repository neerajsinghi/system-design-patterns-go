# Retry with Exponential Backoff and Jitter

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the retry with exponential backoff and jitter pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The retry that made it worse
<!-- show: title -->
**Arjun:** Maya, the payments database failed over for a few seconds this morning. Our service retried every failed call immediately, in a tight loop. The database came back, then fell over again, twice. Weren't retries supposed to help?

**Maya:** Retries help with transient failures, where the same request would succeed a moment later. But retrying immediately hammers a dependency that's already struggling. And when thousands of clients retry in lockstep, they produce synchronized waves of load. That's the thundering herd, and it can keep a recovering service down.

**Arjun:** So I should stop retrying?

**Maya:** No. Retry the right errors, wait longer after each failure, cap the wait, add randomness so clients spread out, and stop retrying altogether when most calls are failing.

## The retry loop step by step
<!-- show: diagram 1 -->
**Maya:** Here's the whole loop. Call the function. If it succeeds, return and refund a little to the budget. If it fails, first ask: is this error retryable? A permanent error, or the context being cancelled or out of time, returns immediately.

**Arjun:** Then it checks attempts.

**Maya:** Right. If no attempts are left, return the error. If there are, check the retry budget: are there more than half the maximum tokens left? If not, return err budget exhausted. Only if all three checks pass do we sleep, for the base delay times two to the power of the retry number, capped, with jitter. Then call again.

**Arjun:** Three gates before a single retry. That feels cautious.

**Maya:** It's meant to be. Each gate stops a different disaster: retrying a bad request forever, blowing the caller's deadline, and a fleet multiplying load on a dead dependency.

**Arjun:** And the sleep itself, does it respect cancellation?

**Maya:** Yes. Sleeping honours the context, so if the caller gives up halfway through a backoff, the loop returns straight away. Both the sleep and the random source are injectable, which is how the tests and the example run instantly and give the same output every time.

## Why jitter matters
<!-- show: points -->
- Exponential: one hundred, two hundred, four hundred milliseconds, up to a cap
- Full jitter: sleep a random time between zero and that delay
- Equal jitter: half the delay, plus a random part of the other half
- Jitter trades predictable latency for a smoother aggregate load
**Arjun:** Why the randomness? Exponential backoff already spreads retries out.

**Maya:** It spreads them out in time, but not between clients. If a thousand clients all failed at the same instant, they all wait one hundred milliseconds, then all wait two hundred, and so on. They stay in lockstep. Jitter breaks that.

**Arjun:** What's the difference between full and equal jitter?

**Maya:** Full jitter sleeps a random amount between zero and the capped delay. It's the best at de-correlating clients. Equal jitter sleeps half the delay plus a random share of the other half, so it guarantees a minimum wait. The AWS Architecture Blog post on exponential backoff and jitter is the classic analysis of the two.

## The retry budget
<!-- show: points -->
- Each failure costs one token; each success refunds a fraction
- Retries are allowed only while tokens are above half the maximum
- Share one budget across all calls to the same dependency
**Arjun:** What exactly is the budget?

**Maya:** It's a gRPC-style retry throttle. Every failure costs one token. Every success refunds a ratio, say a tenth of a token. Retries are allowed only while the tokens are above half the maximum. When the dependency is healthy, the bucket stays full. During an outage, failures drain it, and retries simply stop.

**Arjun:** And it has to be shared?

**Maya:** Yes, one budget per dependency, shared by every call. A budget per request would know nothing about the outage happening around it.

**Arjun:** Isn't the max attempts setting enough on its own?

**Maya:** No. Max attempts limits each request. During an outage, every single request still uses all its attempts, so the dependency sees several times its normal load exactly when it can least take it. The budget is what limits the client as a whole. In the healthy case you get the retries, in the outage you don't.

## What the Go demo does
<!-- show: points -->
- Transient: two 503 errors, then success on the third attempt
- Permanent: a 400 wrapped as permanent is never retried
- Outage: the shared budget cuts five attempts down to one
**Arjun:** What does the example in the repo show?

**Maya:** Three stories with a fake sleep and seeded randomness. First, the dependency returns service unavailable twice, then succeeds. The policy uses full jitter, so it backs off thirty-seven milliseconds, then thirteen, and the third attempt works.

**Arjun:** Thirteen is shorter than thirty-seven. Isn't backoff supposed to grow?

**Maya:** The ceiling grows. The actual sleep is a random point below it, so it can be shorter. Second story: a bad request wrapped with Permanent is tried once and returned. Third: a full outage with a shared budget of six tokens. The first request makes three attempts before the budget hits half, then every later request makes one attempt instead of five.

## How retries multiply
<!-- show: points -->
- Three attempts at each of three hops is twenty-seven times the load
- Retry at one layer, ideally the one closest to the user
- Always pair retries with a timeout on the whole loop
- Retried writes need an idempotency key
**Arjun:** Our request goes through a gateway, the order service and the inventory service. Should each one retry?

**Maya:** That's the most common mistake. Retries at every layer multiply. Three attempts at each of three hops is twenty-seven times the load on the bottom service, exactly when it's weakest. Retry at one layer, ideally the one closest to the user.

**Arjun:** Anything else that bites?

**Maya:** Two things. Retries add latency to the failure path and can blow the caller's deadline, so always combine them with a timeout. And retrying a non-idempotent call, like charging a card, can duplicate the side effect. Pair those with an idempotency key.

## What not to retry
<!-- show: points -->
- Retry timeouts, 503s, connection resets and throttling responses
- Don't retry validation errors, auth failures or other 4xx errors
- Don't retry a dependency you already know is down
**Arjun:** So which errors are worth retrying?

**Maya:** Idempotent calls that fail transiently: timeouts, five oh three, connection resets, throttling responses. Never validation errors or auth failures. A bad request will be just as bad in four hundred milliseconds. You can pass a Retryable function to the policy to decide for everything else.

**Arjun:** And if the dependency is clearly down?

**Maya:** Then don't keep knocking. Let a circuit breaker short-circuit the calls instead. The budget limits the damage, but a breaker stops it.

## What to remember
<!-- show: points -->
- Retry only transient errors, on idempotent operations
- Back off exponentially, cap the delay and add jitter
- A shared retry budget stops a retry storm during an outage
- Retry at one layer, inside a timeout
**Arjun:** So: retry only what can succeed later, wait longer each time with randomness, and let a shared budget switch retries off when everything is failing.

**Maya:** That's it. And retry in one place. The best retry policy in the world still turns into a storm if every layer of the stack runs its own.
