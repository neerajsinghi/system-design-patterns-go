# Leaderboard and Top-K

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the leaderboard and top-K pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## What's my rank?
<!-- show: title -->
**Arjun:** Maya, our game leaderboard is falling over. The top one hundred is fine with an index on score. But every profile page shows "you are number eight hundred thousand", and that query counts every row ahead of the player.

**Maya:** Right. Count where score is greater than mine is a range scan as long as your rank. A player at eight hundred thousand costs eight hundred thousand index entries per page view. And players around me needs the rank first, then an offset query, which is another scan of the same length.

**Arjun:** And every score update rewrites the index entry, so at thousands of updates a second the index itself is the hot spot.

**Maya:** Exactly. What you want is an order statistics structure, where rank is logarithmic, not linear. Redis sorted sets are the famous example, and the repo builds the same thing.

## A skip list with spans
<!-- show: diagram 1 -->
**Maya:** Here's the structure. The bottom level is every player in order: alice one hundred and twenty, bob ninety-five, carol ninety, dave sixty, eve forty. Higher levels skip over nodes. And every forward pointer stores a span, how many nodes it jumps.

**Arjun:** So how do you find dave's rank?

**Maya:** Start top left. Head to carol has span three, so take it. At carol, the next jump on level two goes to eve, which would overshoot, so drop a level. Carol to dave has span one. Three plus one is four, so dave is number four. You add up spans along the search path instead of counting nodes.

**Arjun:** And the dotted line from the map?

**Maya:** That's the hash map from member to score. On an update you look up dave's current score in constant time, which tells you where his node is, so you can unlink it and relink it at the new score.

## Why skip lists
<!-- show: points -->
- Random node heights, no rebalancing
- Search, rank and range are order log N expected
- Ties broken by member name, so the order is total
- Fold time into the score if first to arrive should win
**Arjun:** Why a skip list and not a balanced tree?

**Maya:** It's simpler. Each node gets a random height, with promotion probability one quarter, which is the Redis default. There's no rebalancing, and range scans just walk the bottom level. Search, rank, and finding the node at a given rank are all logarithmic expected time, so top one hundred and around me are log N plus the entries you return.

**Arjun:** What about two players with the same score?

**Maya:** The repo breaks ties by member name ascending, so the order is total and deterministic. Redis breaks ties by reverse name instead. If you want whoever got there first to rank higher, fold the time into the score rather than relying on update order.

## What the Go demo does, part one
<!-- show: points -->
- One hundred thousand players, two hundred thousand updates
- Rank lookup visits twenty-six nodes, not one hundred thousand rows
- Average thirty-one nodes over a thousand random players
**Maya:** The example loads one hundred thousand players into a Sorted Set and applies two hundred thousand score updates. Looking up one player ranked around eighty-two thousand visits twenty-six skip list nodes, using the Rank Steps function. A count star over the table would touch one hundred thousand rows. Over a thousand random players, the average is thirty-one nodes.

**Arjun:** And the around me query?

**Maya:** Around returns up to N players on each side. The neighbours of that player all share the same score, so their order comes from the name tie break. And near the leader it's cut short rather than shifted, so asking for three on each side around the leader returns only four entries. The Leaderboard type wraps it all in a read write lock, so increment by is one atomic step, like a single Redis command.

## Trending: too many keys to count
<!-- show: points -->
- Space-Saving keeps only k counters
- A new item evicts the minimum and takes its count plus one
- Reported counts are upper bounds; error is at most N over k
- Anything above the smallest counter is guaranteed to be kept
**Arjun:** Product also wants trending hashtags. Can I use the same sorted set?

**Maya:** The key set is unbounded there. Anyone can type a new hashtag, and most appear once. Exact counters mean memory that grows forever. If the key set is bounded, keep exact counts and take the top K with a size K min heap. For an open stream, use Space-Saving.

**Arjun:** How does it work?

**Maya:** Keep only k counters. A monitored item increments. A new item, when all counters are taken, evicts the item with the smallest count m, and takes over at m plus one, remembering m as its possible overestimate. Every count is an upper bound, the error is at most N over k, and anything that truly occurred more often than the smallest counter is guaranteed to be monitored.

## What the Go demo does, part two
<!-- show: points -->
- Fifty counters instead of nearly ten thousand exact counts
- Skewed stream: true top ten found exactly
- Flatter stream: only eight of ten, until k rises to two hundred
**Maya:** The trending part streams three hundred thousand hashtag events through a fifty counter summary. On a strongly skewed stream it finds the true top ten exactly. The smallest counter is about two thousand nine hundred, and the true tenth tag has almost four thousand mentions, so it could not have been missed.

**Arjun:** And when the distribution is flatter?

**Maya:** That's the important lesson. The bound rises to about four and a half thousand, above the true tenth tag. The overlap drops to eight out of ten, and some reported counts are almost entirely error. Raising k to two hundred brings the bound down to under nine hundred, and the top ten is exact again. Choose k so that N over k sits well below the counts you care about.

## Scaling and when not to
<!-- show: points -->
- A sorted set lives in memory on one node
- Shard by region or league, merge top lists
- Approximate global rank from score histograms
- Never use Space-Saving for billing or quotas
**Arjun:** The board is in memory on one node. What if it doesn't fit?

**Maya:** Shard by something users understand: region, league, season. Each shard is exact, and global top one hundred is a scatter-gather of each shard's top one hundred. Exact global rank gets expensive, so each shard publishes a histogram of score buckets, and you estimate "you are in the top three per cent" from that.

**Arjun:** And weekly boards?

**Maya:** One key per period that expires, or periodic snapshots so last week's standings stay queryable and you can rebuild a lost board. And never use Space-Saving where you need exact counts, like billing or quotas.

## What to remember
<!-- show: points -->
- Spans turn rank into a log N walk
- A map finds a member's node for updates
- Space-Saving finds heavy hitters in fixed memory
- Pick k so N over k is below the counts you need
**Arjun:** So: for exact ranks, a skip list with spans plus a map gives me rank, top N and around me in log time. For an unbounded stream, Space-Saving gives me heavy hitters in fixed memory with a known error bound.

**Maya:** That's it. Just size k for your distribution, and plan how to shard and snapshot the board. Sharding and windowed stream aggregation on the main page are the natural follow-ups.
