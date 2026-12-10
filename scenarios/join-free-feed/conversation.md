# Scenario: The Home Feed JOIN That Melts the Database

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the join-free feed scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Spinners every evening
<!-- show: title -->
**Arjun:** Maya, every evening at peak our photo app's database CPU sits at a hundred per cent and the home feed takes seconds to load. People see spinners and time-outs. The strange thing is nobody touched the feed query in a year. It used to take a few milliseconds.

**Maya:** The code didn't change, but the data did. At launch people followed a dozen accounts and posts had a handful of likes. Now the average user follows hundreds and popular posts have thousands of likes. Same query, much bigger graph.

**Arjun:** We added read replicas and it got better.

**Maya:** For a few weeks, until the graph grew again. Let's figure out why that keeps happening.

## What the symptoms tell us
<!-- show: points -->
- CPU fine in the day, pinned at the evening peak, same query plan
- Rows read per feed grow with follows and likes, not traffic
- Latency is fast off-peak, seconds at peak, slow after peak too
- Each new replica moves the cliff later but doesn't remove it
**Arjun:** Where would you start?

**Maya:** Rows read per request. If that number keeps rising while traffic is flat, the cost lives in the data, not the load. Here it rises with follow counts and like counts.

**Arjun:** And why is it still slow after the peak ends?

**Maya:** Queues. Once demand exceeds what the database can serve, the backlog grows every second. Requests that time out still run, because the database doesn't know the client gave up. So the backlog drains for a while after traffic drops. In the demo, views kept timing out for about fourteen seconds after the peak ended.

## Root cause: work proportional to the graph
<!-- show: points -->
- The JOIN reads every follow, every followee's post, and every like
- About 2,800 work units to return a 20-item page
- The same work repeats on every single page view
- Replicas multiply capacity by a constant; cost grows with the graph
**Maya:** The query takes the accounts you follow, joins their posts, joins each author for name and avatar, counts each post's likes, sorts by time and keeps twenty. To return twenty posts it reads every follow edge, every post by every followee so it can sort them, and every like row of those twenty posts for the count.

**Arjun:** How much is that in practice?

**Maya:** With eighty follows, five posts each and a few hundred likes on popular posts, about two thousand eight hundred work units for a twenty item page. And nothing is stored, so a million views of the same feed run the same join a million times.

**Arjun:** Couldn't we just add an index?

**Maya:** The follows and posts indexes already exist. The cost isn't finding the rows, it's how many rows the query must touch.

## The fix: a feed built for reading
<!-- show: points -->
- CQRS: commands write normalized tables, feeds read a separate store
- Materialized view: one row per viewer and post, author name embedded
- Like counts live in one counter row per post, looked up on read
- Celebrities: one outbox each, merged in at read time
**Maya:** The fix uses three patterns. First, CQRS: split the write model from the read model. Commands still write the normalized tables, but feeds are read from a separate store built for that one query.

**Arjun:** And that store is the materialized view?

**Maya:** Yes. One denormalized row per viewer and post, with the author's name embedded, maintained from the tables' change stream. A feed read becomes one partition range scan: one hundred and eighty three work units at the median, instead of two thousand seven hundred and ninety.

**Arjun:** Why not embed the like counts too, while you're at it?

**Maya:** Because a like is the most frequent write. Embedding it means one like rewrites a row for every follower of the author. So like counts live in one counter row per post, looked up at read time. A like writes two rows. Author names change rarely, so those are embedded.

## Celebrities and hybrid fan-out
<!-- show: points -->
- Pushing a celebrity post would write one row per follower
- Instead, each celebrity gets one outbox partition
- Readers merge the outboxes of celebrities they follow
- Worst case read: four partitions, 244 work units
**Arjun:** What about accounts with huge followings?

**Maya:** That's the fan out feed pattern, in its hybrid push and pull form. A regular post is pushed into each follower's partition. But a celebrity post isn't. Each celebrity gets one outbox partition, and readers merge the outboxes of the celebrities they follow.

**Arjun:** So a celebrity post costs what?

**Maya:** Two rows instead of three hundred and twenty six, for an account with three hundred and twenty five followers. The read pays a little: each partition costs sixty one work units, so a viewer following all three celebrities reads four partitions, two hundred and forty four units. That's the worst case, and still under the invariant of three hundred.

## What the Go demo does
<!-- show: points -->
- Seeded graph: 400 regular users and 3 celebrities
- 60-second script: 10 views a second, 30 at peak
- Broken: Social DB Home Feed Join. Fixed: Feed View Home Feed
- Fixed: 4 millisecond median, no time-outs, all feeds match the JOIN
**Arjun:** How does the repo show all this?

**Maya:** It builds a seeded graph of four hundred regular users and three celebrities, then runs the same sixty second script against both versions: ten feed views a second, thirty at peak, plus new posts, likes, a celebrity post and two renames. Cost comes from the Cost values reported by Social DB's Home Feed Join and by Feed View's Home Feed and Apply methods.

**Arjun:** And the results?

**Maya:** Broken runs at about half capacity off peak, which is why it shipped. At peak, demand is one hundred and forty to one hundred and fifty per cent, the median latency is over three seconds and six hundred and eighty of a thousand views time out. Fixed peaks at twelve per cent load, four milliseconds median, zero time-outs, and after the final catch up every one of the four hundred feeds equals what the JOIN returns.

## The price: writes and staleness
<!-- show: points -->
- A regular post writes 81 rows; a rename rewrites 391
- The projector catches up once a simulated second
- 250 views missed a recent post or showed an old name
- Your own post must still show up in your own feed
**Arjun:** This can't be free.

**Maya:** It isn't. The cost moves to the write path. A regular post is copied into about eighty followers' partitions, and a rename rewrites every embedded copy of the name, three hundred and ninety one rows here. Run renames asynchronously and rate limited.

**Arjun:** And the view lags behind the tables?

**Maya:** Up to one catch up interval, one second here. Of the thousand views, two hundred and fifty missed a post from the last second or showed an old name. That's fine for a feed, but not for your own post in your own feed, so real apps add read your writes on the client or from the write side.

## What to remember
<!-- show: points -->
- If rows per request grow with the data, replicas only buy time
- Precompute the read: CQRS plus a materialized view
- Embed what rarely changes, reference what changes often
- Pull celebrity posts at read time instead of fanning them out
**Arjun:** So the real bug was doing graph sized work for a page sized answer, on every view.

**Maya:** Exactly. Build the answer once, on write, in a store shaped like the read. Embed stable fields, reference volatile ones like likes, and treat celebrities differently. The celebrity threshold is a trade: each pulled account adds a read, each pushed post costs a write per follower.

**Arjun:** Pay on write, read one partition, and accept a second of lag.

**Maya:** That's it. The main page links to the CQRS, materialized view and fan out feed patterns in Go.
