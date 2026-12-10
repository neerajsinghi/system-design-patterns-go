# Fan-out Feed (push, pull, hybrid)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the fan-out feed pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## One post, millions of writes
<!-- show: title -->
**Arjun:** Maya, our home timeline copies each new post into every follower's inbox. It's fast to read and worked great, until a creator with millions of followers joined. Now one post from her backs up the whole write pipeline, and OTP texts arrive late too.

**Maya:** You've met the skewed follower graph. Most accounts have a few hundred followers, and a handful have tens of millions. A design that's cheap for one case is pathological for the other. Reads vastly outnumber writes, and users expect the timeline instantly, so you can't just give up on fast reads.

**Arjun:** So what are the options?

**Maya:** Push, pull, or a hybrid of the two. And because you mentioned OTPs, we'll also talk about the notification storm, which is a separate problem on the same write path.

## Push, pull and hybrid
<!-- show: points -->
- Push: copy the post ID into every follower's inbox; reads are one lookup
- Pull: store the post once; merge followed outboxes at read time
- Hybrid: push for normal authors, pull for celebrities
- All three return identical timelines; only the cost differs
**Arjun:** Push is what we do now. What's pull?

**Maya:** Fan out on read. Store the post once in the author's outbox. When someone opens the timeline, fetch and merge the outboxes of everyone they follow. Writes are trivial, but reads get expensive for users who follow thousands of accounts.

**Arjun:** And the hybrid?

**Maya:** Push for normal authors. For authors at or above a follower threshold, skip the fan out and merge their outboxes at read time. Each read pays for a few celebrity outboxes, and no single post costs millions of writes. That's the classic design Twitter described, with timelines in Redis and celebrity tweets merged in at read time.

## The three paths in one picture
<!-- show: diagram 1 -->
**Maya:** The diagram has three boxes. In the write path, a normal author's post is pushed into follower inboxes, while a celebrity's post goes only to the celebrity outbox.

**Arjun:** And the read path merges them.

**Maya:** Right. When a user opens the timeline, we take their inbox, plus the outboxes of only the celebrities they follow, then merge, dedup, sort, and return the top N posts. The third box is the notification path. A celebrity post really does create one push per follower, into the social lane. OTP and payment pushes go into the transactional lane, which the dispatcher drains first. Each provider, APNs and FCM, sits behind its own token bucket.

**Arjun:** Why can't notifications be pulled lazily like the timeline?

**Maya:** Because a push notification has to actually be sent to each device. There's no read time to defer it to. So instead of avoiding the work, we control its order and rate.

## The notification dispatcher
<!-- show: points -->
- Priority lanes: transactional, social, marketing
- Starvation limit: a lane skipped n times gets the next send
- One token bucket per provider; throttled APNs never blocks FCM
- Coalescing turns a like storm into one push per user per window
**Arjun:** So strict priority: OTPs always first?

**Maya:** Strict until a limit. Pure strict priority lets a busy transactional lane starve the others forever. This implementation uses a starvation limit: a lower lane passed over n times in a row gets the next send. The default is twenty. So each backlogged lower lane gets at least about one send in n plus one.

**Arjun:** And coalescing?

**Maya:** Social pushes with the same user and collapse key merge while queued. A like storm becomes one alice and forty one others liked your post, per user per window. In the example, a storm of two hundred thousand likes becomes four thousand pushes with a five second window. With one first in, first out queue, the OTP ninety ninth percentile was about forty nine seconds behind a celebrity post. With lanes, zero.

## What the Go demo does
<!-- show: points -->
- New takes a strategy, a celebrity threshold and an inbox cap
- Publish writes the outbox, and inboxes unless the author is pulled
- Timeline filters by follows, merges, dedups by ID, sorts, trims
- New Dispatcher, Enqueue and Dispatch run the notification lanes
**Arjun:** What does the repo's code look like?

**Maya:** New takes the strategy, push, pull or hybrid, a celebrity threshold and an inbox cap. Publish appends to the author's outbox, and unless the author is pulled, to every follower's inbox. Inboxes are bounded, like real systems that keep only the newest few hundred entries in a cache.

**Arjun:** And Timeline?

**Maya:** It takes the newest posts from the inbox, filtered by the current follow set, so unfollows work without deleting anything. It adds the newest posts from each pulled author's outbox, dedups by post ID, sorts newest first and trims. A test checks all three strategies return identical timelines. On the notification side, New Dispatcher takes providers with rates, Enqueue picks a lane, and Dispatch runs each clock tick.

## Edge cases that bite
<!-- show: points -->
- Push does not backfill: new followers see only future posts
- Dedup: a post can be in an inbox and an outbox after a threshold change
- Crossing the threshold needs hysteresis or a backfill job
- Pushing to inactive followers is wasted work
**Arjun:** Why would a post be in both an inbox and an outbox?

**Maya:** If it was pushed before the author crossed the celebrity threshold. That's why Timeline dedups by ID. The reverse is worse: a celebrity who drops below the threshold stops being pulled, and their pulled era posts were never pushed. Real systems use hysteresis or a backfill job.

**Arjun:** Anything else?

**Maya:** Push doesn't backfill, so a new follower sees only future posts, while pull shows history immediately. Push work for inactive users is wasted, so many systems push only to recently active followers. And lanes don't add capacity: the storm still drains at the provider rate. A marketing push misclassified as transactional defeats the whole scheme.

## Choosing a strategy
<!-- show: points -->
- Push: even graph, reads must be very fast
- Pull: small systems, write-heavy authors, freshness first
- Hybrid: social-network scale with a skewed graph
- Ranked feeds: fan-out only produces candidates
**Arjun:** So hybrid always wins?

**Maya:** At social network scale with a skewed graph, usually. But push is fine when the graph is fairly even and reads must be very fast. Pull suits small systems, or when freshness matters more than read latency. And hybrid costs you threshold tuning and two code paths.

**Arjun:** What about a ranked For You feed?

**Maya:** Don't precompute it. When ranking depends heavily on read time signals, the feed is computed per request from candidates, and fan out only produces those candidates. Facebook's News Feed was built mainly on fan out on read for that reason.

## What to remember
<!-- show: points -->
- Push makes reads cheap; pull makes writes cheap
- Hybrid pushes normal authors and pulls celebrities
- Dedup by post ID and filter by the current follow set
- Lanes, starvation limits, rate limits and coalescing tame push storms
**Arjun:** So: push for most people, pull for celebrities, merge at read time, and for notifications, put OTPs in their own lane with rate limits and coalescing.

**Maya:** That's it. Each pushed inbox is really a per user materialized view, and the dispatcher is just priority plus a token bucket.
