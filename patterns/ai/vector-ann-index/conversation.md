# Vector ANN Index (IVF)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the vector ANN index pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## Search that gets slower every month
<!-- show: title -->
**Arjun:** Maya, our semantic search took five milliseconds at launch. The corpus has grown a hundred times, and now it's around half a second. We just compare the query against every stored embedding.

**Maya:** That's a flat, brute force index. Every query scores every vector, so latency grows in a straight line with the corpus. With ten million embeddings of seven hundred sixty eight dimensions, that's billions of multiply adds for every single query.

**Arjun:** Can't we add a normal database index?

**Maya:** A B tree orders one dimension. Space partitioning trees like k d trees stop working above a few dozen dimensions, where almost every cell is equally close to the query. You need an approximate nearest neighbour index. Today we'll look at the inverted file index, called IVF.

## Bucket, then refine
<!-- show: diagram 1 -->
**Maya:** The diagram has two halves. On the left, the offline build. We run k means on a training sample to find a number of centroids, called n list. Each centroid owns a cell of the space. Then every vector is filed in the list of its nearest centroid.

**Arjun:** And on the right, the query.

**Maya:** Right. The query is compared with all the centroids, and we keep the n probe nearest ones. In the picture, it probes list two and list three. Only the members of those lists are scored exactly, and a top k heap keeps the best results. Everything in the other lists is skipped.

**Arjun:** So we never look at most of the data.

**Maya:** That's the whole trick. We give up a little recall, sometimes missing a true neighbour, to avoid scanning most of the corpus.

## The n probe dial
<!-- show: points -->
- n probe 1: recall 0.608, scans 1.5 per cent of the corpus
- n probe 8: recall 0.973, scans about 8 per cent
- n probe 32: recall 0.997, scans about 32 per cent
- n probe equal to n list gives exactly the flat answer
**Arjun:** Why would you ever miss a neighbour?

**Maya:** Because it sits just across a cell boundary. With n probe of one, you only look in the nearest cell. Each extra probe catches more of those. With n probe equal to n list, you scan everything and get exactly the flat answer.

**Arjun:** What do the numbers look like?

**Maya:** The example indexes twenty thousand vectors with one hundred lists. At n probe one, recall at ten is zero point six zero eight and it scans one and a half per cent of the corpus. At eight, recall is zero point nine seven three for about eight per cent of the work. At thirty two, zero point nine nine seven for about a third. Recall rises fast, then flattens: the last few per cent cost the most.

**Arjun:** Is training expensive?

**Maya:** In the example, about the work of two hundred eighty flat queries, so it pays for itself after roughly three hundred queries at n probe eight.

## When the data drifts
<!-- show: points -->
- Centroids are a snapshot of the training data
- New topics get cut along boundaries that mean nothing for them
- New-topic recall fell to 0.691; after retraining, 0.958
- Old-topic recall slipped too, from 0.973 to 0.957
**Arjun:** What happens as we keep adding documents?

**Maya:** New vectors are filed under the nearest existing centroid. That's fine if they look like the training data. But the example adds eight thousand vectors from sixteen new topics without retraining. At n probe eight, recall on new topic queries drops to zero point six nine one.

**Arjun:** Why so much?

**Maya:** Their true top ten is scattered over almost six lists on average, against about three for old topics, because the old centroids split them along meaningless boundaries. Even old topic recall slips a little. After retraining on a four thousand vector sample, new topic recall goes back to zero point nine five eight. So retraining isn't optional, it's part of operating the index.

## What the Go demo does
<!-- show: points -->
- Flat scans everything and is the ground truth for recall
- IVF Train runs k means plus plus seeding, then Lloyd iterations
- Search returns results plus vectors scanned and lists probed
- Work is counted in vectors scanned, not wall time
**Arjun:** Walk me through the repo's code.

**Maya:** There are two indexes. New Flat scores everything with a min heap of size k, and it's the ground truth recall is measured against. New IVF takes the dimension, n list and a metric, cosine or L two. Train runs k means plus plus seeding from a seeded generator, then Lloyd iterations until nothing changes. An empty cluster is moved onto the farthest point.

**Arjun:** And the rest?

**Maya:** Add files a vector under its nearest centroid, and returns an error before training. Search takes the query, k and n probe, and reports centroids compared, lists probed and vectors scanned. Retrain re-runs k means on stored vectors and re-files everything. Searches share a read lock. Work is measured as vectors scanned, so the numbers are the same on every machine.

## Costs and production alternatives
<!-- show: points -->
- Unbalanced lists make some queries far more expensive
- HNSW: a proximity graph, no training, better incremental inserts
- Product quantisation compresses vectors to fit billions in RAM
- Filters like tenant equals 42 can starve the probed lists
**Arjun:** What are the downsides besides retraining?

**Maya:** Lists are unbalanced. In the example the largest is two and a half times the average, so some queries cost much more. And at n probe one, a query scans two hundred ninety eight vectors rather than the average list size of two hundred, because the nearest list tends to be a big one in a dense region.

**Arjun:** Is IVF what people actually run?

**Maya:** HNSW is the most common choice today. It's a layered graph you walk greedily towards the query. It needs no training and handles inserts better, but the graph links cost memory and deletes are awkward. Product quantisation, IVF PQ, compresses each vector to a few dozen bytes. And filtering is hard: post filtering can return fewer than k results, pre filtering can fall back to brute force.

## When not to use it
<!-- show: points -->
- Below about 100 thousand vectors, a flat scan is fast and exact
- You need exact results, like legal discovery
- Data changes quickly and you cannot retrain
**Arjun:** When should I not bother?

**Maya:** For small corpora, below about a hundred thousand vectors, a flat scan is fast, exact and needs no training. When you need exact results with strict guarantees. And when data changes quickly and you can't retrain, HNSW handles incremental inserts better.

**Arjun:** And recall I just trust?

**Maya:** Never. It's approximate, so measure recall against a flat index on real queries. Your RAG answers are capped by the index's recall.

## What to remember
<!-- show: points -->
- IVF buckets vectors by centroid, then scans only nearby lists
- n probe trades recall for work, without rebuilding
- Retrain when the data drifts, or recall quietly falls
- Measure recall against a flat index
**Arjun:** So: cluster once, search only the nearest few buckets, turn n probe up until recall is good enough, and retrain when the data moves.

**Maya:** Exactly. Bucket, then refine. And remember the same idea shows up in geospatial indexes, with geohash cells instead of learned centroids.
