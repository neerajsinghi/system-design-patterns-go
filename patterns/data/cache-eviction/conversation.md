# Cache Eviction Policies (FIFO, LRU, LFU, W-TinyLFU)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about cache eviction policies. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The nightly cliff
<!-- show: title -->
**Arjun:** Maya, our product cache has a great hit ratio all day, then every night around two it falls off a cliff, and the database gets hammered until morning traffic warms it back up. Nothing changed in the code.

**Maya:** What runs at two?

**Arjun:** The nightly export job. It reads every product once.

**Maya:** There's your culprit. Your cache is full, so every new entry pushes an old one out, and the choice of victim decides the hit ratio. With LRU, the export makes each one-off key look like the hottest item in the system, and it evicts your genuinely hot data to make room. A bad eviction policy quietly turns a cache into a pass-through.

## Three access patterns that break caches
<!-- show: points -->
- Scans: thousands of keys read exactly once
- Shifting popularity: yesterday's hit keeps a huge count
- Skew: a small fraction of keys gets most reads
**Arjun:** Is a scan the only thing to worry about?

**Maya:** There are three patterns to design for. Scans, like your export, a crawler or an analytics job. Shifting popularity: yesterday's trending item still has a huge access count, and a pure frequency cache keeps it long after nobody reads it. And skew: real traffic is roughly Zipfian, a small fraction of keys gets most reads, and the policy has to find and keep that fraction.

**Arjun:** So recency gets fooled by scans, and frequency gets fooled by change.

**Maya:** Exactly. That's the tension every policy is trying to resolve.

## Four policies
<!-- show: points -->
- FIFO: evicts the oldest insert, no work on reads
- LRU: evicts the least recently read; one scan flushes it
- LFU: evicts the least frequently read; old favourites never leave
- W-TinyLFU: a frequency sketch judges who stays
**Arjun:** Run me through the options.

**Maya:** FIFO evicts the oldest insert. It does no bookkeeping on reads, so it's cheap, but it ignores how hot an entry is. LRU evicts whatever was read least recently. It adapts instantly to what's hot now, but one scan flushes the whole hot set.

**Arjun:** And LFU?

**Maya:** LFU evicts the least frequently read entry, breaking ties by recency. It resists scans and is near optimal when popularity is stable, but old favourites never leave. W-TinyLFU, the policy behind Java's Caffeine, tries to get both: scan resistance and adaptation.

## How W-TinyLFU decides
<!-- show: diagram 1 -->
**Maya:** Here's W-TinyLFU. Every new key lands in a tiny window LRU, one per cent of capacity. The main region, an LRU with the other ninety nine per cent, holds everything else.

**Arjun:** And the diamond in the middle?

**Maya:** That's the admission contest. When the window overflows, the key it pushes out becomes a candidate, and it competes with the main region's LRU victim. The count-min sketch, at the bottom, estimates how often each has been read. If the candidate is read more often, it joins main and the victim is dropped. If not, the candidate is dropped and the victim stays.

**Arjun:** So a scanned key with a count of one just loses.

**Maya:** Yes, it passes straight through without disturbing the hot set. And notice the dotted line: every Get increments the sketch, including misses. The sketch has four rows, and every ten times capacity reads it halves all its counters. That's how stale popularity fades and a newly hot key can win admission.

## What the Go demo does
<!-- show: points -->
- All four implement one Policy interface with O of 1 operations
- LRU and FIFO: a linked list plus a map
- LFU: one list per access count and a min frequency pointer
- Sketch: four rows of one-byte counters that saturate at 15
**Arjun:** How is it built in the repo?

**Maya:** All four types implement one Policy interface with Get, Put, Len and Name, safe for concurrent use behind one mutex, and constant time per operation. LRU and FIFO are a linked list plus a map. LRU moves an element to the front on Get. FIFO never does.

**Arjun:** Constant time LFU sounds tricky.

**Maya:** The classic layout: one list per access count, and a pointer to the lowest non-empty list. A read moves the entry up one list, and eviction takes the least recent entry of the lowest list. The sketch uses four rows of one-byte counters, eight times capacity wide, saturating at fifteen. A Replay function runs the same trace through each policy so you can compare hit ratios.

## The results
<!-- show: points -->
- Stable skew: LFU 76 per cent, W-TinyLFU 74, LRU 71, FIFO 67
- Add scans: LRU drops to 44 per cent, LFU and W-TinyLFU hold 52 to 54
- Add a popularity shift: W-TinyLFU 52 per cent, LFU falls to 46
**Arjun:** So which one wins?

**Maya:** Depends on the traffic, and the example shows why. A cache of five hundred over ten thousand items with skewed reads: LFU gets about seventy six per cent, W-TinyLFU seventy four, LRU seventy one, FIFO sixty seven. Popularity never changes, so pure frequency is close to optimal.

**Arjun:** Then add the export job.

**Maya:** Four hundred one-off keys every thousand requests. LRU drops to forty four per cent and FIFO to about forty three. LFU and W-TinyLFU resist the scan at around fifty four and fifty two. Then the third run also shifts popularity halfway through. LFU's old favourites squat in the cache, and it falls to about forty six. W-TinyLFU forgets old hits and stays near fifty two, the best of the four.

## Trade-offs and when to choose
<!-- show: points -->
- LRU: small local caches driven by recency, like sessions
- LFU: stable popularity, like static assets or reference data
- W-TinyLFU: large shared caches with mixed traffic
- FIFO: extreme throughput where read contention matters most
**Arjun:** Any downsides to W-TinyLFU?

**Maya:** More moving parts and approximate counts. A count-min sketch can over-count, so a few unlucky one-off keys still get admitted. The sketch costs memory and a hash per read, and it has its own tuning, width and reset interval. Caffeine packs four-bit counters, about eight bytes per entry. This one uses thirty two.

**Arjun:** And when should I not bother?

**Maya:** If the cache can hold the whole working set, or you already hit around ninety nine per cent, eviction isn't your problem. Then T T Ls and invalidation decide freshness. Otherwise: LRU for small recency-driven caches, LFU for stable popularity, W-TinyLFU for big shared caches, FIFO when lock contention on reads matters more than the last few per cent.

## What to remember
<!-- show: points -->
- The eviction victim decides the hit ratio
- Recency is fooled by scans; frequency is fooled by change
- W-TinyLFU admits a key only if the sketch rates it hotter
- Measure with your own traces before tuning
**Arjun:** Let me summarise. LRU gets flushed by scans, LFU never forgets, and W-TinyLFU makes newcomers prove they're hotter than the victim, while slowly forgetting old counts.

**Maya:** Exactly. That's why Caffeine uses it, and Ristretto in Go uses TinyLFU admission too. Even Linux's page cache uses two lists so a single read doesn't promote a page. Same scan-resistance idea.

**Arjun:** So my two o'clock cliff goes away with an admission filter.

**Maya:** That's the bet. Replay a real trace through each policy first, just like the example does, and let the hit ratios decide.
