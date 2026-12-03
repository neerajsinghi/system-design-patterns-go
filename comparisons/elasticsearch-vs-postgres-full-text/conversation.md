# Elasticsearch/OpenSearch vs PostgreSQL full-text search

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between Elasticsearch or OpenSearch and PostgreSQL full-text search. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, our product search is a LIKE query with wildcards on both sides, and it is slow and useless. Someone already opened a ticket to stand up an Elasticsearch cluster. Is that the obvious fix?

**Maya:** It is the obvious fix people reach for, not always the right one. A LIKE with a leading wildcard cannot use a normal B-tree index, does no stemming and gives no ranking. But PostgreSQL has real full-text search built in, and it is good enough for a lot more than people expect. Start there, and move when relevance or scale, not habit, demands it.

## How Postgres does it
<!-- show: diagram 1 -->
**Maya:** Follow the diagram. When you insert or update a row, a generated column runs to tsvector over the title and body. That normalises the text into stemmed lexemes. A GIN index then maps each lexeme to the list of rows containing it.

**Arjun:** And the query side?

**Maya:** You turn the user's input into a tsquery, for example with web search to tsquery. The index finds matching rows, in the same transaction as any other query, so you can join and filter on relational columns freely. Then ts rank scores each match, and you order by rank with a limit.

**Arjun:** So what is the weak spot?

**Maya:** Ranking. Look at the last box. ts rank has to read the tsvector of every matching row, and it scores each document on its own, without knowing how rare a word is across the table. Matching scales well. Ranking a huge match set gets expensive.

## How a search engine does it
<!-- show: diagram 2 -->
**Maya:** Elasticsearch and OpenSearch look like this. An index request goes into an in-memory buffer plus a translog. On a refresh, every second by default, the buffer becomes a new immutable segment, and only then is it searchable. Background merges combine small segments into larger ones.

**Arjun:** And a query fans out?

**Maya:** Yes. A coordinating node sends it to one copy of every shard. Each shard scores its matches with BM25 using term statistics, and the coordinator merges the top results. That fan-out and the segment design are what make it fast at scale, and also what make it only near real time.

**Arjun:** So I save a product and search does not show it yet. That is not a bug?

**Maya:** It is a normal property of a search engine. Idle shards even skip background refreshes until a search arrives. UIs usually read the record back by ID after a save instead of re-running the search.

## Why ranking differs
<!-- show: points -->
- BM25 weighs term frequency, rarity across the index, and length
- Postgres ranking uses no corpus-wide statistics
- Weights and length normalisation get you decent ordering
- Typo tolerance in Postgres comes from pg trgm, outside full-text
**Arjun:** How much better is BM25 really?

**Maya:** It combines three signals: how often the term appears in the document, with diminishing returns; how rare the term is across the whole index; and document length against the average. Search for postgres replication slot in a corpus full of Postgres articles, and slot counts for more than postgres.

**Arjun:** And Postgres cannot do that?

**Maya:** Not without building it yourself or using an extension. You can weight the title above the body and normalise by length. By default ts rank ignores length, so a long, rambling page can outrank a short, precise one. And if a product manager will tune synonyms and boosts every week, a search engine gives them far better tools.

## Where each one sits
<!-- show: diagram 3 -->
**Maya:** This chart puts search features left to right and operational overhead bottom to top. Built-in Postgres sits bottom left: modest ranking, nothing new to run. Elasticsearch and OpenSearch sit top right, with very similar capabilities, since OpenSearch forked from Elasticsearch in twenty twenty-one.

**Arjun:** What is ParadeDB doing in the middle?

**Maya:** Its pg search extension adds a BM25 index inside Postgres, built on Tantivy. It shows a middle ground exists, though you still run and upgrade an extension. The positions are judgments, not measurements.

## Keeping the index in sync
<!-- show: points -->
- Dual writes from the app drift and nothing repairs them
- Use change data capture from the write-ahead log
- Delivery is at least once, so indexing must be idempotent
- Watch the replication slot, or WAL fills the disk
**Arjun:** If we do add a cluster, can the app just write the row and then index the document?

**Maya:** That is dual writes, and it drifts. A crash between the two, or any writer that bypasses that code path, leaves the index wrong with nothing to repair it. The robust option is change data capture. A connector like Debezium reads the Postgres write-ahead log through a replication slot, takes an initial snapshot, then streams every committed change in order.

**Arjun:** What about duplicates after a restart?

**Maya:** Delivery is effectively at least once. Use the primary key as the document ID and the row version or log position as an external version, so an old replayed change cannot overwrite a newer one. And monitor the slot: if the consumer stops, Postgres keeps WAL for it and disk usage grows.

## How to decide
<!-- show: diagram 4 -->
**Arjun:** Walk me through the decision for our shop.

**Maya:** First question: must results reflect the write just committed? If yes, and built-in ranking is good enough, Postgres full-text. If ranking is not enough, Postgres with a BM25 extension. If freshness can lag, ask whether search quality is a product feature: typo tolerance, synonyms, facets on millions of documents. If yes, Elasticsearch or OpenSearch fed by CDC.

**Arjun:** And if quality is not a feature?

**Maya:** Then only move if the corpus or query load outgrows the database. There is also a separate branch: logs or events at high volume go straight to a search engine. For a product catalogue, the most common production shape is both: Postgres as the system of record, and the cluster as a derived read model.

## What to remember
<!-- show: points -->
- Start with a tsvector and a GIN index in Postgres
- Move for relevance or scale, not habit
- A search cluster is a derived copy, never the source of truth
- Feed it with CDC and idempotent, versioned indexing
**Arjun:** Last one. Could Elasticsearch just become our database?

**Maya:** No. It is durable, but it has no multi-document transactions, visibility is near real time, and mapping changes often mean a reindex. Keep the source of truth elsewhere and make sure you can rebuild the index from scratch. Also, the primary shard count is fixed at creation, so plan for growth.

**Arjun:** Postgres first, a cluster when the product needs it, and CDC between them.

**Maya:** That is it. The patterns on the main page, like CDC cache invalidation and the idempotent consumer, show the sync mechanics in Go.
