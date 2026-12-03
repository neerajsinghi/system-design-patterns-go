# Write-Through Cache

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the write-through cache pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The balance that looked wrong
<!-- show: title -->
**Arjun:** Maya, we use cache-aside for account balances. On every write we delete the cache entry, and the next read loads it from the database. But users top up their wallet and immediately look at the balance, so the very next read is always a miss. And once in a while someone sees the old balance for a moment.

**Maya:** That's the classic cache-aside weakness for data that's written and then read right away. The invalidation makes the next read pay a full miss, and there's a window where a reader and a writer race. For balances, sessions or settings, you want the cache to stay warm and correct after every write. That's a write-through cache.

**Arjun:** So the cache gets updated instead of deleted?

**Maya:** Yes, but in a strict order. Every write goes through the cache layer, which writes to the store first, synchronously, and only then updates the cache.

## The write and read paths
<!-- show: diagram 1 -->
**Maya:** In the diagram, the app calls Set with a key and value. The cache first locks a stripe for that key, then calls Put on the store.

**Arjun:** And the alt block is the two outcomes?

**Maya:** Right. If the store says OK, the cache sets its entry to the new value and returns OK to the app. If the store returns an error, the cache passes the error back and leaves its entry untouched. So the cache can never hold a value the store doesn't have.

**Arjun:** What about reads at the bottom?

**Maya:** Get serves straight from the cache. On a miss, for example after a restart when the cache is empty, it falls back to the store and fills the entry.

**Arjun:** Why lock a stripe at all? The store write is already ordered.

**Maya:** Two concurrent Sets on the same key. Writer A puts ten in the store, writer B puts eleven. Then B updates the cache to eleven, and A, a bit late, updates it to ten. Now the store says eleven and the cache says ten. The per-key lock makes the order writes reach the store match the order they reach the cache.

## What the Go demo does
<!-- show: points -->
- Sixty-four striped mutexes, picked by an FNV hash of the key
- Set and Delete: store first, cache only on success
- A miss takes the key's lock before reading the store
- Mem Store can fail the next puts on demand
**Arjun:** Show me how the repo does it.

**Maya:** The Cache type has a lock For function that hashes the key with FNV and picks one of sixty-four mutexes. Set takes that lock, calls Put on the store, and updates the in-memory map only if the put succeeded. Delete follows the same rule: store first, then cache.

**Arjun:** Why does the read path need the lock too?

**Maya:** Because of slow reads. Say a miss reads the old value from the store, then stalls. Meanwhile a write stores and caches a new value. If the slow read then fills the cache, it overwrites new with old. Taking the key's stripe lock on a miss prevents that. Hits just use a read lock.

**Arjun:** And the example program?

**Maya:** It sets Alice's balance to one hundred and shows store and cache agree. Then it makes the store reject the next put, tries to set nine hundred ninety-nine, and shows the cache still says one hundred. A thousand reads are all hits. Finally it builds a fresh empty cache over the same store, and the first read misses and refills.

## What it costs
<!-- show: points -->
- Every write pays store latency plus cache latency
- It caches values that may never be read
- Writes that bypass the cache still make it stale
- A crash between store and cache leaves a missing entry
**Arjun:** So what's the catch?

**Maya:** Every write now pays store latency plus cache latency. It also caches everything written, so write heavy keys that are rarely read just waste memory.

**Arjun:** And if a batch job updates the database directly?

**Maya:** Then the cache is stale, because the write went around it. Write-through only helps writes that pass through it. Pair it with a time to live, or change data capture invalidation, to catch those.

**Arjun:** Is the store and cache update atomic?

**Maya:** No. If the process crashes after the store write but before the cache update, the cache is stale or missing an entry. But it never holds a phantom value that the store doesn't have. That's the guarantee.

## Write-through versus the alternatives
<!-- show: points -->
- Cache-aside: invalidate on write, load lazily
- Write-through: store first, then cache, synchronously
- Write-behind: cache first, store later in batches
- Read replicas face the same read-your-writes problem
**Arjun:** How do I choose between this, cache-aside, and write-behind?

**Maya:** Cache-aside is the default when reads dominate and you don't mind a miss after each write. Write-through is for data that's read right after it's written and must be fresh. Write-behind is for when write latency matters more than durability, like counters, because it acknowledges from memory and persists later.

**Arjun:** So write-through is the safe one and write-behind is the fast one.

**Maya:** Fair summary. Write-through never acknowledges a write the store doesn't have. Write-behind does, and can lose it on a crash.

## When to use it and when not to
<!-- show: points -->
- Use for sessions, carts, feature flags, settings
- Avoid when writes are frequent and reads are rare
- Avoid when write latency is critical
- Avoid when many writers skip the cache
**Arjun:** Give me the rule of thumb.

**Maya:** Use it when data is read soon after being written and readers must see the latest value. User sessions, shopping carts, feature flags, account settings. Avoid it when writes are frequent and reads rare, because you pay double for nothing. Avoid it when write latency is critical, and when lots of other services modify the store without going through the cache.

**Arjun:** Any real systems built this way?

**Maya:** Amazon's DynamoDB Accelerator, called DAX, writes through to the table and updates its item cache. Hibernate's second level cache in read write mode updates the cache as part of the write. And storage controllers and CPUs have write-through modes, where a write is acknowledged only after it reaches the backing store.

## What to remember
<!-- show: points -->
- Write the store first, then the cache, on success only
- A failed store write leaves the cache untouched
- Per-key locks keep store and cache in the same order
- Writes that bypass the cache need a TTL or CDC
**Arjun:** Let me sum it up. Every write goes to the store first, and the cache is updated only if that succeeds. Per-key locks keep concurrent writes and slow misses from leaving the cache out of order. Reads after a write are hits, and they're fresh.

**Maya:** And you pay store latency on every write, so keep it for data that's read soon after it's written. If other writers can go around it, add a time to live or change data capture so the cache doesn't drift.
