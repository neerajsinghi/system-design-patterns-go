# Scenario: A Celebrity Post Floods the Push Pipeline

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the notification storm scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## The login codes never came
<!-- show: title -->
**Arjun:** Maya, support is flooded with tickets saying the login code never came. The codes do arrive, but a minute or two late, after they've expired. It started right after a celebrity with millions of followers posted a photo.

**Maya:** What does the fan out job do when someone posts?

**Arjun:** One new post push per follower, appended to the notification queue. Same as always.

**Maya:** The same queue that carries login codes and your order is out for delivery?

**Arjun:** Yes, there's only one queue.

**Maya:** Then we already have the first clue. Let's look at what the providers are telling us.

## What the dashboards show
<!-- show: points -->
- Provider dashboards show mostly 429 too many requests
- Push throughput falls below the provider's normal limit
- Worker CPU pegged while successful sends stay flat
- Users get 40 separate liked your comment pushes in a row
**Maya:** The Apple and Google push services, APNs and FCM, are answering mostly four twenty nine, too many requests. And throughput is actually below the provider's normal limit.

**Arjun:** How can we send less when we're trying harder?

**Maya:** Because providers punish senders who ignore throttling. Over limit senders get a smaller allowance. And worker CPU is pegged while successful sends stay flat, so most calls are wasted: either four twenty nine retries, or pushes to tokens that were rejected as unregistered hours ago.

**Arjun:** And the users who complain about forty like notifications in a row?

**Maya:** Fans piled onto the comments, and every like became its own push.

## Root cause: four mistakes stacked
<!-- show: points -->
- One queue: a login code waits behind the entire storm
- Workers make 2,000 calls a second; each provider accepts 400
- Immediate retries draw more 429s and a halved allowance
- Unregistered tokens retried forever; every like its own push
**Maya:** There are four causes. One queue for every kind of push, so a login code's delay equals the time to drain everything ahead of it.

**Arjun:** Second, the rate.

**Maya:** Right. The workers can make two thousand calls a second, but each provider accepts four hundred. Every call past that is a four twenty nine, the tight retry is another four twenty nine, and the provider halves the allowance for the next second. Third, every error is treated as transient. About one device in twenty no longer has the app. Unregistered is permanent, but the workers retry it forever, so those pushes never leave the queue and eat allowance valid pushes need. Fourth, no coalescing.

## The fix: lanes and a token bucket
<!-- show: points -->
- A queue per provider and priority lane; transactional drains first
- Starvation limit so social pushes still get a share
- Token bucket per provider at 360 a second, below the 400 limit
- Zero 429s, so no retries and no penalty
**Maya:** The fix is mostly the fan out feed pattern's Dispatcher. First, a queue per provider and per priority lane. Transactional pushes are drained first, so login codes skip the storm. Their p99 goes from one minute forty four seconds to ten milliseconds.

**Arjun:** Couldn't a big transactional spike starve social pushes completely?

**Maya:** That's what the starvation limit is for. After twenty consecutive sends that passed over a sendable social push, the social lane gets the next one. Second, a token bucket per provider, set at three hundred and sixty a second, under the four hundred limit. That gives zero four twenty nines, so no retries and no penalty.

**Arjun:** Isn't sending at ninety per cent slower than sending flat out?

**Maya:** It's faster. The storm drained in thirty five seconds instead of over two and a half minutes. Sending under the limit is what makes throughput go up.

## Coalescing and dead tokens
<!-- show: points -->
- Coalesce likes per user and comment over a five second window
- One push says someone and 41 others liked your comment
- Unregistered errors are marked Permanent and dead-lettered
- 993 pushes parked; later pushes to dead tokens are dropped
**Maya:** Third, likes are coalesced per user and comment for five seconds. Instead of forty two pushes, a commenter gets one that says a user and forty one others liked your comment.

**Arjun:** And the dead tokens?

**Maya:** Pushes go to workers through a dead letter queue. The handler maps an unregistered response to Permanent, so the push is parked instead of retried, and the token is marked dead. Each dead token costs exactly one call. Nine hundred and ninety three pushes were parked for the token cleanup job, and later pushes to those tokens are dropped before they're sent.

**Arjun:** Why park them instead of just deleting the tokens?

**Maya:** The queue records why and when each failed, and you can alert on its depth. A sudden jump usually means a bad token upload or a certificate problem, and then you want to redrive those pushes.

## What the Go demo does
<!-- show: points -->
- 10 millisecond ticks; same seeded traffic for both versions
- 20,000 followers, 5 per cent stale tokens, 300 busy comments
- Broken: one FIFO, retry twice, then back to the tail
- Fixed: Dispatcher with token buckets, then a dead-letter queue
**Arjun:** What does the simulation run?

**Maya:** Time moves in ten millisecond ticks. Twenty thousand followers each have one device, and five per cent of tokens are stale. All of them get the new post push at time zero, three hundred get forty two likes each, and ten transactional pushes a second arrive for the first minute. Each provider accepts four hundred calls a second and halves the allowance after a four twenty nine.

**Arjun:** And the results?

**Maya:** Broken retries every failure twice on the spot, then puts it back at the tail of one queue. It got three hundred and eighty thousand four twenty nines and never stopped spinning before the four minute cap. Fixed got none, and the most pushes any phone received dropped from forty five to four.

## The trade-offs
<!-- show: points -->
- Coalescing is a floor on delay: no social push before five seconds
- Social pushes arrive later so transactional ones arrive on time
- The rate limit must be shared across all sender hosts
**Arjun:** What did we give up?

**Maya:** Speed for social pushes. The coalescing window is a floor on delay, not just a cap. In this run, no social push went out sooner than five seconds, and the tests check that. Pick the window from how stale a push can be before it's not worth sending: seconds to a minute for likes, zero for messages and anything transactional.

**Arjun:** And in production, with many sender hosts?

**Maya:** The rate limit has to be shared across hosts, or split between them, not held in one process. And with fifty million followers, fan out becomes a background job that pages through followers, and the biggest accounts might only push to a sample.

## What to remember
<!-- show: points -->
- Separate lanes so urgent pushes never wait behind a storm
- Send below the provider's limit; ignoring 429s makes it worse
- Treat permanent errors as permanent: dead-letter them
- Coalesce noisy pushes per user and object
**Arjun:** So priority alone would have fixed the login codes, but not the provider throttling.

**Maya:** Exactly. You need both. Separate lanes for urgency, a token bucket below the limit so you're never punished, a dead letter queue so permanent failures stop costing calls, and coalescing so users aren't buzzed forty times.

**Arjun:** Prioritise, pace, park the dead, and bundle the noise.

**Maya:** That's it. The main page has the numbers and links to the fan out feed, token bucket and dead letter queue patterns in Go.
