# Cache-Aside (Lazy Loading)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the cache-aside pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## The database is the bottleneck
<!-- show: title -->
**Arjun:** Maya, our profile service reads the same few thousand user rows over and over, and the database is pegged. Someone said just put Redis in front of it. Is it really that simple?

**Maya:** The idea is simple. Getting it right takes more care. The usual approach is cache-aside, also called lazy loading. The application manages the cache explicitly, and the cache doesn't sit in the write path or need to know about your tables.

**Arjun:** What can go wrong with a cache?

**Maya:** Two classics. Stale data forever, when an invalidation gets missed. And the cache stampede: a hot key expires, and hundreds of concurrent requests miss at the same moment and all hit the database together.

## The read and write protocol
<!-- show: points -->
- Read: check the cache; on a miss, load, store with a TTL, return
- Write: update the database, then invalidate the cache entry
- The next read repopulates it
- Only data that is actually read gets cached
**Arjun:** Walk me through the basic protocol.

**Maya:** On a read, look in the cache. On a hit, return it. On a miss, load from the database, store the result with a T T L, and return it. On a write, update the database first, then delete the cache entry. The next read repopulates it.

**Arjun:** Why delete instead of writing the new value into the cache?

**Maya:** Because deleting is simpler and harder to get wrong. Updating the cache from the write path means the cache needs to understand the data shape, and two concurrent writers could leave the older value in the cache. Delete, and let the next read load the truth. If you really need the cache updated on every write, that's a different pattern, write-through.

## Coalescing the stampede
<!-- show: diagram 1 -->
**Maya:** This diagram shows the read path with stampede protection. Many goroutines call Get for key k. If it's a hit and not expired, they get the value straight away.

**Arjun:** And on a miss?

**Maya:** Look inside the miss branch. The cache asks: is there already an in-flight load for k? If not, it makes one call to the database, stores the value with a T T L, and returns it. If yes, the caller just waits for the shared load. So one hundred concurrent misses become one database query.

**Arjun:** That's the singleflight idea.

**Maya:** Exactly, the same idea as Go's singleflight package, which came out of groupcache. And the note at the bottom is the write path: update the database, then invalidate k.

## What the Go demo does
<!-- show: points -->
- 100 concurrent requests on a cold key: 1 database query
- 1,000 more reads while fresh: still 1 query
- Write, invalidate, read: the new value with 1 more query
- 500 lookups of a missing user: 1 query with negative caching
**Arjun:** What does the repo show?

**Maya:** The example fires one hundred concurrent requests at a cold key. The database sees one query, with ninety nine shared waiters. Then a thousand more reads while the entry is fresh: still one query, a thousand hits.

**Arjun:** And writes?

**Maya:** It renames Ada to Grace: update the database, then invalidate. The next read returns Grace, with one more query. Six simulated minutes later the T T L expires and the next read reloads. The clock is injected, so tests step through expiry with no sleeping. Finally, a scraper asks for user four oh four, which doesn't exist, five hundred times. Only one query reaches the database.

## Three subtle details
<!-- show: points -->
- The shared load ignores the first caller's cancellation
- Errors go to every waiter but are never cached
- Invalidate during a load marks it stale so it is not cached
**Arjun:** What's subtle in the implementation?

**Maya:** Three things. First, the shared load runs with context without cancel. If the first caller gives up, the load still finishes for everyone else, while each caller's own context still limits how long it waits.

**Arjun:** Second?

**Maya:** Errors are passed to every waiter but never cached, so a database blip doesn't become a cached failure. Third, and my favourite: Invalidate marks any in-flight load as stale. Picture a load that read the old row, then a write happens and invalidates, then the load finishes. Without the stale flag, it would cache the pre-write value after the invalidation, and you'd serve old data for a full T T L.

## Missing keys and synchronized expiry
<!-- show: points -->
- Negative caching: cache not found for a short TTL
- Without it, scrapers enumerating IDs all hit the database
- A key created after a cached miss stays hidden unless invalidated
- TTL jitter stops keys loaded together expiring together
**Arjun:** Tell me more about the user four oh four case.

**Maya:** That's negative caching. When the loader returns not found, the miss itself is cached for a short T T L, thirty seconds in the example. Without it, lookups for deleted items, mistyped URLs, or scrapers enumerating IDs bypass the cache entirely, and every single one hits the database.

**Arjun:** But what if the user signs up during those thirty seconds?

**Maya:** Then they stay invisible until the negative entry expires, unless the writer invalidates the key on create. So invalidate on create, not just on update. And the other option is T T L jitter: each entry's T T L is shortened by a random fraction, so keys loaded together after a deploy don't all expire in the same second and stampede again.

## Trade-offs and when not to use it
<!-- show: points -->
- First reads and reads after expiry pay the full miss latency
- Every writer must invalidate; one that forgets causes staleness
- Bad: reads that must always see the latest write
- Bad: huge random working sets, or writes faster than rereads
**Arjun:** What's the cost?

**Maya:** The first read of every key, and every read after expiry, pays the full miss latency. Reads and writes can still race, so invalidation plus T T L bounds staleness but doesn't eliminate it. And every caller must follow the protocol: one service that forgets to invalidate after a write causes staleness for everyone.

**Arjun:** When shouldn't I use it?

**Maya:** When reads must always see the latest write: use the database or write-through. When the working set is too large or too uniformly random to get a useful hit rate. Or when writes are so frequent that entries get invalidated before anyone reads them again. The good fit is read-heavy data where some staleness is fine: profiles, product catalogues, configuration.

## What to remember
<!-- show: points -->
- Read through the cache, load on miss, store with a TTL
- Write the database, then delete the cache entry
- Coalesce concurrent misses so a hot key costs one query
- Never cache errors; do cache not found, briefly
**Arjun:** Let me summarise. Check the cache, load on a miss, store with a T T L. Write the database, then invalidate. Coalesce misses so a stampede becomes one query.

**Maya:** Yes. Plus the guard rails: don't cache errors, do cache not found briefly, add jitter, and make sure a load that raced with a write never caches the old value.

**Arjun:** So Redis in front of the database is the easy part.

**Maya:** Exactly. The protocol around it is the real work. Facebook's memcache paper describes this same look-aside design, with delete on write and leases to stop stampedes and stale sets.
