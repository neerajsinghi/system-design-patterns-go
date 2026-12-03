# CQRS

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the CQRS pattern. This is the script of the narrated video; [the main page](README.md) has the full write-up and the Go code.*

## One model, two jobs
<!-- show: title -->
**Arjun:** Maya, our inventory tables are a mess. The reservation code needs a clean, normalised shape so it never oversells stock. But the warehouse dashboard wants low-stock items across every warehouse, sorted, with order counts. Every dashboard query is a pile of joins, and every index we add for it slows down reservations.

**Maya:** That's the exact pain CQRS was named for. You have one model trying to serve two very different jobs, so it's bad at both. And you can't scale the reads separately from the writes, because they hit the same tables.

**Arjun:** So what's the alternative? Two databases?

**Maya:** Two models, at least. One side accepts commands and enforces the rules. The other side answers queries. They're connected by a log of what happened.

## How the two sides connect
<!-- show: diagram 1 -->
**Maya:** Walk through the diagram from the left. A client sends a command, like reserve this SKU, quantity two. The command handler, here called Inventory, validates it against the small amount of state it needs. Is the quantity positive, does the SKU exist, is there enough stock.

**Arjun:** And if it passes?

**Maya:** It records a fact, a StockReserved event, in the append-only event log. Then a projector reads the log from the last position it saw, and updates a read model that is denormalised for one specific query. When the client asks for low stock, it reads that model directly. No joins, no validation.

**Arjun:** So the read side never checks business rules at all?

**Maya:** Never. It just reflects what the write side already decided. That's what keeps both sides simple.

## The catch: eventual consistency
<!-- show: points -->
- The read model trails the write model
- A user may not see their own write right away
- The read model is derived, so you can delete and rebuild it
- New views can be added later by replaying the log
**Arjun:** Hang on. If the projector runs after the write, the dashboard is stale for a while.

**Maya:** Yes, and that's the main cost. The two sides are eventually consistent. Someone reserves the last keyboards, and for a moment the dashboard still shows them as available. If your product needs every read to reflect the latest write, CQRS is the wrong tool.

**Arjun:** What do I get back for that?

**Maya:** Freedom. The read model is fully derived, so if it gets corrupted you delete it and rebuild it from the log. If marketing wants a new view next quarter, say orders per SKU, you write a new projector and replay history into it. The write model never changes.

**Arjun:** And scaling? That was half my complaint.

**Maya:** Each side gets its own storage and indexes. The write model stays small, focused on invariants, so its indexes only serve validation. The read side can use whatever store suits the query, a search engine, a cache, a wide denormalised table, and you scale it on its own. Dashboard traffic spikes stop slowing down reservations, because they no longer touch the same tables.

## What the Go demo does
<!-- show: points -->
- Inventory is the write model: Add Stock and Reserve
- Rejected commands emit no events
- Stock View is the read model, updated by Sync
- Sync skips records it has already seen
**Arjun:** Show me how the repo builds this.

**Maya:** The example runs a small warehouse. Inventory is the write model, with Add Stock and Reserve. It adds twenty keyboards, five mice and three monitors, then tries some reservations. Reserving two monitors for order C fails because only one is left, and reserving a webcam fails because the SKU is unknown. Rejected commands produce no events at all.

**Arjun:** And the dashboard?

**Maya:** That's Stock View. Before anyone calls Sync, its low-stock query returns nothing, because it's at position zero. After Sync applies the events, asking for items with fewer than three available shows the monitor and the mouse, each with reserved counts and order counts.

**Arjun:** Why is Sync a manual call?

**Maya:** So the lag is visible and the tests are deterministic. In production it would be a consumer loop on Kafka, a change stream or an outbox. The demo also builds a brand new view from the log and shows it matches the old one exactly.

## Projections must be idempotent
<!-- show: points -->
- Track a position and skip anything already applied
- Replays, duplicates and concurrent syncs must be safe
- Event schemas evolve, so projectors must handle old shapes
**Arjun:** What goes wrong in practice?

**Maya:** The projector is where most bugs live. Messages get redelivered, two syncs run at once, or you replay from the start. If the projector blindly adds every record, the reserved count doubles. The demo tracks a position and skips records it has already seen, so repeated or concurrent syncs are safe.

**Arjun:** And ordering?

**Maya:** Same thing. Events have to be applied in log order, and their schema changes over time, so the projector must understand older shapes. If you rename a field and forget that, the next full rebuild crashes halfway through history. The tests also check that an incremental view equals one rebuilt from scratch, and that concurrent reservations never oversell.

## When not to bother
<!-- show: points -->
- Great for dashboards, search and feeds over a transactional core
- Pairs naturally with event sourcing
- Overkill for CRUD where reads and writes share a shape
- Read replicas are the simpler same-shape alternative
**Arjun:** So should every service do this?

**Maya:** No. Martin Fowler's write-up warns that CQRS adds risky complexity for most systems. You're running two models, a log and a projector. For a simple CRUD app where the screen looks like the table, it's pure overhead.

**Arjun:** And if my only problem is read load, not read shape?

**Maya:** Then start with read replicas. They're same-shape copies, much cheaper to run. Reach for CQRS when the shapes differ sharply, or when you need several different views of the same data. A common production form is an OLTP database for writes, with change data capture through something like Debezium feeding Elasticsearch for queries.

## What to remember
<!-- show: points -->
- Commands enforce rules and append events
- Queries read denormalised views built from those events
- The read side lags: plan for eventual consistency
- Views are disposable: rebuild them from the log
**Arjun:** Let me summarise. The write side only decides yes or no and writes events. The read side turns those events into whatever shape each query wants. And I accept that the read side runs a little behind.

**Maya:** That's it. Only pay that price when reads and writes truly want different shapes or different scale. And because the views are derived, you can always throw one away and rebuild it. The event sourcing and materialized view patterns linked on the main page are the natural next steps.
