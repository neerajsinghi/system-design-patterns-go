# Bloom Filter

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the Bloom filter pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## Is this username taken?
<!-- show: title -->
**Arjun:** Maya, our sign-up form checks whether a username is taken on every keystroke. That's a database query each time, and almost every answer is no, the name is free. It's a lot of load for a boring answer.

**Maya:** That shape comes up everywhere. Is this URL already crawled? Does this file on disk contain this key? Is this password in a breach list? You ask millions of times, most answers are no, keeping the full set in memory is too expensive, and asking the database every time is too slow.

**Arjun:** So I want a cheap way to say no.

**Maya:** Exactly. That's a Bloom filter. It can tell you definitely not, or probably yes.

## Bits and hashes
<!-- show: diagram 1 -->
**Maya:** A Bloom filter is just a bit array plus a few hash functions. Look at the diagram. To test user forty two, you hash it k times, which gives bit positions, here three, nine and fourteen. Then you look at those bits in the array.

**Arjun:** And adding a name sets those same bits to one?

**Maya:** Right. Now the two exits. If any of those bits is zero, the name was definitely never added, so you skip the database entirely. If all of them are one, it's maybe present, and you check the database.

**Arjun:** Why only maybe?

**Maya:** Because other names may have set those same bits between them. That's a false positive. But there are never false negatives: if you added it, its bits are all set, guaranteed.

## How big does it need to be?
<!-- show: points -->
- About 9.6 bits per item and 7 hashes for 1 per cent false positives
- Each ten times better rate costs only about 4.8 more bits per item
- Size does not depend on how long the keys are
- 100,000 usernames at 1 per cent: about 117 KiB
**Arjun:** How much memory are we talking?

**Maya:** There's a formula for the optimal size given the item count and a target false positive rate. For one per cent, it works out to about nine point six bits per item and seven hash functions. And each tenfold improvement in the rate costs only about four point eight more bits per item.

**Arjun:** Regardless of key size?

**Maya:** Regardless. A username or a long URL costs the same few bits. The example sizes a filter for one hundred thousand usernames at one per cent: about one hundred and seventeen kibibytes. A plain Go map of the same names costs several mebibytes.

**Arjun:** And if one per cent isn't good enough?

**Maya:** The example prints a tuning table for one hundred thousand items. Ten per cent needs four point eight bits per item and three hashes, about fifty eight kibibytes. One in a thousand needs fourteen point four bits and ten hashes, about one hundred and seventy five kibibytes. One in ten thousand needs nineteen point two bits and thirteen hashes. Every extra nine of accuracy is just a few more bits per item.

## What the Go demo does
<!-- show: points -->
- New sizes the filter from item count and target rate
- One FNV pass plus a mixed second hash: double hashing
- Bits packed into 64-bit words, guarded by a read-write mutex
- EstimatedFPR warns you when the filter is overfilled
**Arjun:** Seven hash functions sounds slow.

**Maya:** The repo cheats, legitimately. The hashes function makes one FNV pass and derives a second hash with a splitmix mix, forced odd. Then Add and Test probe h1 plus i times h2, modulo the size, for each i. That's the Kirsch Mitzenmacher double hashing technique, which keeps the false positive rate of independent hashes.

**Arjun:** Is it safe to share between goroutines?

**Maya:** Yes. Bits are packed into sixty four bit words, and a read-write mutex guards them. New validates input and refuses absurd sizes rather than panicking. And the tests actually measure the real false positive rate, by probing one hundred thousand keys that were never inserted, and require it within half to one and a half times the target.

## The sign-up check in numbers
<!-- show: points -->
- 50,000 checks for new names
- 49,498 answered by the filter alone
- 502 sent to the database, exactly the 1 per cent expected
**Arjun:** So how does it do on my sign-up problem?

**Maya:** The example runs fifty thousand sign-up checks for new names. The filter alone answers forty nine thousand four hundred and ninety eight of them. Only five hundred and two go to the database, and all of those are false positives, one per cent, exactly as designed.

**Arjun:** So ninety nine per cent of the load disappears.

**Maya:** For the no answers, yes. And the false positives aren't wrong answers, just wasted database checks. The database still has the final say.

## Overfilling and deletes
<!-- show: points -->
- Sized for 10,000 at 1 per cent: 15.7 per cent at 20,000 items
- At 40,000 items: about 68 per cent false positives
- No deletion: clearing bits would create false negatives
- Need deletes? Use a counting or cuckoo filter
**Arjun:** What happens if we get more users than we planned for?

**Maya:** Accuracy collapses fast. The example sizes a filter for ten thousand items at one per cent. At twenty thousand items the estimated rate is about sixteen per cent. At forty thousand, about sixty eight per cent. That's why EstimatedFPR exists: compute it from the actual insert count and alert before it degrades.

**Arjun:** Can I remove a name when an account is deleted?

**Maya:** No. Clearing a bit might clear it for other names too, and then you'd get false negatives, which breaks the one guarantee you have. If you need deletes, use a counting filter or a cuckoo filter. You also can't list or count members.

## When not to use it
<!-- show: points -->
- Good: SSTable reads, cache-penetration guards, crawler dedup
- Bad: false positives unacceptable and no fallback check
- Bad: you need deletes, or the set fits in memory exactly
**Arjun:** Where else is this used?

**Maya:** RocksDB, LevelDB, Cassandra and HBase keep a Bloom filter per SSTable file, so a point read skips files that can't contain the key. It's also a guard in front of a cache, so lookups for keys that don't exist never reach the database. And for distributed joins, you can send a filter instead of the whole key set. Filters with the same size and hash count can even be merged with a bitwise OR.

**Arjun:** And when should I not use one?

**Maya:** When false positives are unacceptable and there's no fallback check. When you need deletes. Or when the set is small enough to just store exactly.

## What to remember
<!-- show: points -->
- Any bit zero: definitely absent. All bits one: maybe present
- Never a false negative; false positives need the real check
- About 10 bits per item at 1 per cent, whatever the key size
- Size it up front and watch the estimated rate
**Arjun:** Let me summarise. A small bit array that answers definitely not or maybe, about ten bits per item at one per cent, and the maybes go to the real lookup.

**Maya:** That's it. Size it for the item count you'll really have, monitor the estimated rate, and never try to delete from it.

**Arjun:** And my sign-up form drops ninety nine per cent of its queries.

**Maya:** For new names, yes. That's the whole trick: make the common answer, no, almost free.
