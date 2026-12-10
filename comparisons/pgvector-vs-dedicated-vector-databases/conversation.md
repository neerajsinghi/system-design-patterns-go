# pgvector vs dedicated vector databases

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about choosing between pgvector and a dedicated vector database such as Pinecone, Milvus, Qdrant or Weaviate. This is the script of the narrated video; [the main page](README.md) has the full comparison.*

## The question
<!-- show: title -->
**Arjun:** Maya, we are adding a support chatbot with retrieval over our help articles and tickets, about three million chunks. A vendor demo told us we need a vector database. Do we?

**Maya:** Probably not yet. pgvector adds a vector column, distance operators and approximate indexes to the PostgreSQL you already run. For most applications with up to a few tens of millions of vectors, it is the simplest correct answer. Dedicated vector databases earn their place when vector search is the main workload and the scale or features outgrow one Postgres node.

## How pgvector answers a query
<!-- show: diagram 1 -->
**Maya:** Follow the diagram. A query embedding comes in with a WHERE clause on tenant and in stock. The planner uses an HNSW index scan, which returns ef search candidates, forty by default. Then Postgres applies the WHERE filter to those candidates.

**Arjun:** Wait, the filter runs after the index?

**Maya:** Yes, the index does not know about the WHERE clause. If the filter keeps ten per cent of rows, you are left with about four results. That is the loop in the diagram: with iterative scans, added in version zero point eight, Postgres goes back to the index for more candidates until enough rows survive. Then it joins to rows, orders by distance and applies the limit.

**Arjun:** And everything else is plain Postgres?

**Maya:** Joins, transactions, backups, row-level security. All of it.

## How a dedicated engine works
<!-- show: diagram 2 -->
**Maya:** A dedicated vector database is built around this one query. An upsert with an ID, a vector and a payload lands in a write log and is acknowledged. Indexes are built in the background over segments or slabs. Each shard holds an HNSW index plus a payload index.

**Arjun:** Why does the payload index sit right next to the vector index?

**Maya:** So the engine can plan the filter inside the search. Qdrant even adds filter-aware edges to its graph if payload indexes exist before the graph is built. Queries go through a router, fan out across shards and merge the top results. That is what spreads vectors over many machines. The price is a separate store your app must keep in sync.

**Arjun:** Keep in sync how? Can't the app just write to both?

**Maya:** Dual writes drift. Use change data capture or an outbox from Postgres, idempotent upserts keyed by row ID, and a way to rebuild from scratch. Deletes flow through the same stream, so watch the lag, or a deleted ticket can linger in answers for a while.

## Graph or clusters
<!-- show: points -->
- IVF: k-means clusters, scan the nearest probes
- IVF needs training and drifts as new data arrives
- HNSW: a layered graph, better speed to recall, more memory
- Both trade recall for work; measure against exact search
**Arjun:** pgvector offers HNSW and IVFFlat. Which one?

**Maya:** IVF clusters vectors with k-means and scans only the nearest clusters, one probe by default. It builds fast and uses little memory, but needs representative data up front, and recall drops when new data drifts from the trained centroids. HNSW walks a layered proximity graph from a sparse top layer down. It needs no training and has a better speed to recall trade-off, but builds slower and uses more memory.

**Arjun:** Our corpus gains new product categories every month.

**Maya:** Then HNSW. And set the knobs by measuring recall against exact search on your own queries.

## Filters and hybrid search
<!-- show: points -->
- Selective filters are the normal case, not the edge case
- Benchmarks without filters mislead
- Embeddings are poor at product codes, error strings and names
- Hybrid search fuses keyword and vector results
**Arjun:** Our chatbot must only see the current customer's tickets. Is that a problem?

**Maya:** That is exactly where systems differ. Nearest ten for tenant forty-two is the normal query. In pgvector, use iterative scans, a B-tree on the filter column so the planner can choose exact search, partial indexes, or partition by tenant. Dedicated engines push filtering into the search. Test your actual filter selectivities.

**Arjun:** And error codes? Users paste them straight in.

**Maya:** Embeddings are poor at exact tokens. Run a full-text query and a vector query and merge them with reciprocal rank fusion. In Postgres you write that SQL yourself. Weaviate, Qdrant and Pinecone have it built in.

## Where each one sits
<!-- show: diagram 3 -->
**Maya:** This chart puts scale-out design left to right and closeness to relational data bottom to top. pgvector is top left: vectors live in your tables, and scale is bounded by one node.

**Arjun:** The dedicated ones cluster bottom right, and Faiss is bottom left.

**Maya:** Right. Milvus and Pinecone sit furthest right because they separate compute from storage. Faiss is a fast index inside your process, with persistence, filtering and distribution left to you. Keeping vectors next to rows is real value: a product deleted in a transaction disappears from search in the same commit, and permissions are the same row-level security.

## How to decide
<!-- show: diagram 4 -->
**Arjun:** Walk me through it for our chatbot.

**Maya:** Already run Postgres? Yes. Does the index fit in memory on one node? Three million chunks, almost certainly. Then, do you need built-in hybrid, quantisation or GPU indexes? If no, pgvector.

**Arjun:** And if it did not fit in memory?

**Maya:** Can you partition by tenant or category? Then pgvector with partitioning. If not, a dedicated vector database fed by change data capture. And without Postgres at all, choose Pinecone or a managed Qdrant, Weaviate or Milvus, or self-host one of those three. Remember the limits too: vector indexes cap at two thousand dimensions, half precision at four thousand.

## What to remember
<!-- show: points -->
- Start with pgvector when vectors describe rows you already store
- Move when the index outgrows one node's memory
- Filters and recall are where systems really differ
- A second store means a sync pipeline and recall monitoring
**Arjun:** One more push. Approximate search is only slightly wrong, so why obsess over recall?

**Maya:** Because recall can fall sharply with selective filters or after drift, silently. A wrong answer does not raise an error. Keep real queries, compute exact top results offline, and track recall per filter pattern. And re-embedding when the model changes is a full rebuild on either side.

**Arjun:** pgvector now, measure recall, and move only when one node runs out.

**Maya:** That is it. The patterns on the main page, like the vector ANN index and RAG retrieval, show each piece in Go.
