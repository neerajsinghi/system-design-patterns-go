# Scenario: One Poll Throttles the Votes Table

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the hot partition scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Half the votes are failing
<!-- show: title -->
**Arjun:** Maya, the talent show final just opened voting and half of all votes are failing with throttling errors. The weird part is the table is only at sixty per cent of its provisioned capacity. And people voting in unrelated polls, like best goal of the week, are seeing vote not recorded too.

**Maya:** And let me guess, someone already doubled the capacity and nothing changed.

**Arjun:** The on call did exactly that. The partition count went from ten to twenty and the error rate barely moved. How is that possible?

**Maya:** Because capacity isn't the problem. Where the writes land is the problem. Let's look at how the table is laid out.

## What the dashboards show
<!-- show: points -->
- Normal evening: 2,000 votes a second, table at 20 per cent
- The final adds 4,000 votes a second to one poll
- One partition takes about 4 times its limit, the rest sit idle
- Unrelated polls on that partition are throttled too
**Maya:** The votes table is keyed by poll ID and has ten partitions, each accepting a thousand writes a second. On a normal night it takes about two thousand votes a second spread over hundreds of community polls. Then the final adds four thousand a second, all for one poll ID.

**Arjun:** So the total is six thousand against a capacity of ten thousand. That should fit.

**Maya:** In total, yes. But look per partition. One of them is getting about four thousand two hundred writes a second, over four times its limit, and the other nine are nearly idle. Any cold poll whose key hashes to that same partition is competing with the final for the same thousand slots each second, so it loses too.

## Root cause: keys are spread, writes are not
<!-- show: points -->
- Each partition key hashes to exactly one partition
- One key with 4,000 writes a second can only ever use one partition
- More partitions move the key, they never split it
- With 20 partitions the busiest one still took about 4,100 a second
**Arjun:** But a partitioned table is supposed to spread load evenly.

**Maya:** It spreads keys evenly, not writes. Every partition key hashes to exactly one partition, and each partition has its own ceiling. A key that receives four thousand writes a second needs four partitions' worth of capacity, but it can only ever use one.

**Arjun:** So when we went to twenty partitions, the key just moved?

**Maya:** Exactly. Adding partitions changes which partition the key lands on, never how many it lands on. With twenty partitions the busiest one still received about four thousand one hundred writes a second, and over thirty one thousand votes were still throttled.

## The fix: salt the hot key
<!-- show: points -->
- Count writes per key over one second; promote keys above 500 a second
- Write a promoted key to one of 20 physical keys with suffixes
- The poll's writes spread over every partition, busiest under 900
- Read it back with scatter-gather: fetch all 20 and sum them
**Maya:** The fix is hot key salting with an adaptive detector. The app counts writes per key over a one second window. Any key above five hundred writes a second gets promoted. From then on, each write for that poll goes to one of twenty physical keys: the plain poll key, then the same key with hash one, hash two, up to hash nineteen.

**Arjun:** And those twenty keys hash to different partitions.

**Maya:** Mostly, yes. The poll's four thousand writes a second spread over every partition, and the busiest one stays under nine hundred. Nobody had to name the final in advance. The detector found it within the second voting opened.

**Arjun:** How do you read the total, though?

**Maya:** Scatter gather. A read of a salted poll fetches all twenty physical keys and sums them. The total stays exact. And because suffix zero is the original key, the votes written before promotion are already included, so nothing has to be migrated.

## Why twenty and not eight
<!-- show: points -->
- Suffixes are hashed like any key, so some partitions get two or three
- With 8 suffixes, the run still throttled 2,424 votes
- Pick a suffix count well above the overload factor, here 4 times
**Arjun:** Twenty sounds like a lot. Four times overload, so wouldn't eight suffixes be plenty?

**Maya:** The repo tried that. The suffixes are hashed to partitions like any other key, so some partitions get two or three of them. With eight, each suffix carries five hundred writes a second, and two of them plus that partition's cold polls add up to about twelve hundred. That run still throttled two thousand four hundred votes, most of them after detection.

**Arjun:** So the number needs to be well above the overload factor.

**Maya:** Right. With twenty, any partition gets at most three suffixes, about six hundred writes a second. If you derived the suffix from the partition map instead of hashing it, you'd get an even spread with a smaller number.

## What the Go demo does
<!-- show: points -->
- Table from the hot key salting package: 10 partitions, FNV hashing
- Same seeded traffic: 400 cold polls plus the finale from second two
- Broken: Unsalted mode. Fixed: Adaptive mode with 20 suffixes
- Fixed throttles 250 votes, all in the detection second
**Arjun:** What does the simulation actually run?

**Maya:** It uses the real Table type from the hot key salting package: ten partitions, F N V hashing, each accepting a thousand writes per simulated second and rejecting the rest. Every second sends two thousand votes to four hundred random cold polls, plus four thousand for the finale from second two. Both runs use the same seeded traffic.

**Arjun:** And the difference between broken and fixed is one setting?

**Maya:** Basically. Broken uses a Salter in Unsalted mode, which writes the plain key, and throttles half of sixty four thousand votes. Fixed uses Adaptive mode with twenty suffixes and throttles two hundred and fifty, all in the second voting opened. That's detection lag: the first five hundred votes land on the plain key before promotion.

## The costs and the alternatives
<!-- show: points -->
- A salted read costs 20 lookups; cold polls still cost 1
- Known hot keys: pre-salt them or use a sharded counter
- One vote per user: keep dedup in a separate per-user item
- Every app server must agree which keys are salted
**Arjun:** What do we pay for this?

**Maya:** Reads. One read of the final's poll costs twenty lookups and twenty times the read capacity. For a tally refreshed every few seconds that's cheap, and a cached rolled up total would hide it completely.

**Arjun:** We knew the final was coming, it was on the TV schedule. Why detect it at all?

**Maya:** Good point. For known keys, pre salt them with the With Hot Keys option, or model the tally as a sharded counter from the start. The test shows pre salting removes even the detection second's throttling. The detector is for keys you didn't predict, like a community poll that goes viral. Production systems usually do both. And if you need one vote per user, keep that check in a per user item written with a condition, and only salt the tally.

## What to remember
<!-- show: points -->
- Partitioned tables spread keys, not writes
- Throttling below total capacity means a hot key
- Salt hot keys across many physical keys, read back with scatter-gather
- Pre-salt keys you can predict; detect the ones you can't
**Arjun:** So the symptom to watch for is throttling while the table as a whole is mostly idle.

**Maya:** That's the signature of a hot key. Find it with per key counts, either in your own app or with the database's contributor insights. Then decide whether the skew is a bad key design, which you fix by choosing a better key, or real skew like this, which no key choice changes.

**Arjun:** Spread the writes, pay on the read, and don't just add capacity.

**Maya:** Exactly. The main page has the full numbers and links to the salting and scatter gather patterns in Go.
