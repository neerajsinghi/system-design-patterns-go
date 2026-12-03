# Scenario: Semantic Search Gets Slow, Then Gets Wrong

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the slow vector search scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Fast, green, and wrong
<!-- show: title -->
**Arjun:** Maya, I'm confused by our semantic product search. Last year it got slow, so we switched to an IVF index and latency went back under the target. Dashboards are green, no request fails. But support says searches in the new categories return products that are only vaguely related. The old categories look fine.

**Maya:** So you've had two incidents, really. First it got slow, then it got wrong. And the second one is invisible to latency and error alerts, because wrong answers don't time out. Let's go back to the beginning.

## Part one: flat search gets slow
<!-- show: points -->
- Launch: 200,000 products, a search under 80 milliseconds
- A year later: over a million products, p99 several hundred ms
- 2.5 times the products means 2.5 times the latency
- Flat search scores every product for every query
**Arjun:** At launch we had two hundred thousand products and a search took under eighty milliseconds.

**Maya:** With a flat index, the exact one, which scores the query against every product. That's linear in the catalogue. Two and a half times the products, two and a half times the latency.

**Arjun:** Couldn't we have cached or added replicas?

**Maya:** Replicas add throughput, not speed. Each query still does all the work. Past a million products, p99 was several hundred milliseconds and the page timed out at peak. So the team shipped an IVF index: k means centroids trained on that day's catalogue, nprobe tuned once, latency fixed. And then nobody looked at it again.

## Part two: the centroids are a snapshot
<!-- show: points -->
- IVF files each new vector under the nearest existing centroid
- New categories scatter across old lists with meaningless boundaries
- A query probes only a few lists, so it misses true neighbours
- New-category searches missed about half their true top ten
**Arjun:** Explain how IVF works, in simple terms.

**Maya:** IVF groups vectors into lists around centroids, like bins. A query finds the nearest few centroids and scans only those lists. The nprobe setting is how many lists it scans. Here it scans about three per cent of the vectors instead of all of them.

**Arjun:** So why are new categories wrong?

**Maya:** Because new vectors are filed under the nearest existing centroid. A category that didn't exist at training time has no list of its own. Its products scatter across whichever old lists happen to be closest, along boundaries that mean nothing for it. A query probes a few lists and misses neighbours filed elsewhere. New category searches missed about half of their true top ten, while launch categories kept recall around zero point nine seven.

## Why raising nprobe is the wrong lever
<!-- show: points -->
- On stale centroids, recall needs nprobe 32, a quarter of the lists
- p99 rises to 334 milliseconds, far over the 100 ms target
- Retraining reaches the same recall at nprobe 3
**Arjun:** Can't we just scan more lists?

**Maya:** You can, and the repo tried it. On the stale centroids, a new category's neighbours are spread across so many lists that getting recall back to zero point nine seven takes nprobe thirty two, a quarter of the lists. p99 goes to three hundred and thirty four milliseconds. You're back over the latency target.

**Arjun:** So it trades one incident for the other.

**Maya:** Exactly. The cause is the partition, not the probe count. Raising nprobe is a reasonable stopgap while a retrain runs, but retraining gets the same recall at nprobe three.

## The fix: tune and retrain on triggers
<!-- show: points -->
- At each stage, lowest nprobe reaching recall at ten of 0.97
- Recall measured against exact search on held-out queries
- Retrain when the corpus has doubled since the last training
- Or when new vectors sit 1.3 times further from their list's centre
**Maya:** The fix uses the vector ANN index pattern in three ways. Serve from IVF. At every growth stage, choose the lowest nprobe that reaches recall at ten of zero point nine seven on held out tuning queries, measured against exact search. And retrain on two triggers.

**Arjun:** What are the triggers?

**Maya:** Growth: the corpus has doubled since the last training. And drift: new vectors sit at least one point three times further from their list's centre than the training data did. That's the signal that new data doesn't fit the old bins. With it, new categories get their own lists, and their recall goes from about half back to zero point nine eight.

## What the Go demo does
<!-- show: points -->
- 32-dimension Gaussian blobs from the Clustered generator
- 40 launch categories, then two waves of 12 new ones
- Six growth stages; latency is modelled, not timed
- Drift monitor uses List Of and Nearest List, then calls Retrain
**Arjun:** How does the repo simulate a million products?

**Maya:** One simulated vector stands for four hundred products, and latency is modelled from the number of vectors scanned and centroids compared, so flat search over two hundred thousand products comes out at seventy six point eight milliseconds. The embeddings are clustered blobs from the pattern's Clustered generator: forty launch categories, then two waves of twelve new ones, over six growth stages.

**Arjun:** And the two designs?

**Maya:** Broken serves flat search for three stages, then trains IVF once on launch categories and never again. Fixed trains at stage one, and at each stage adds vectors, checks its triggers, calls Retrain if needed and re tunes nprobe. The drift monitor uses only the public methods List Of and Nearest List. Broken breaks the latency target twice and the recall target three times. Fixed breaks neither.

## The costs
<!-- show: points -->
- Five trainings instead of one: about 6 million distance computations
- Repaid after about 1,000 queries compared with flat search
- Centroid table is 16 KB, 2 per cent of vector storage
- IVF is approximate: recall stays below 1.0
**Arjun:** Retraining sounds expensive.

**Maya:** Five trainings cost about six million vector to centroid distance computations, against about one point three million for broken's single training. But at stage six, a fixed query does a hundred and fifty eight vector scans and a hundred and twenty eight centroid comparisons, where flat search would do six thousand two hundred and fifty. The whole run's training is repaid after about a thousand queries.

**Arjun:** And stage five didn't retrain at all?

**Maya:** Right. It added more of the categories it had just learned, so drift was only one point one one and the corpus grew by a third. Neither trigger fired. In production, build the new index in the background, check its recall, then swap it in, keeping the old one for rollback.

## What to remember
<!-- show: points -->
- Flat search is linear: latency grows with the catalogue
- IVF centroids are a snapshot; new data can make it fast and wrong
- Measure recall per segment, not just latency and errors
- Retrain on growth or drift, then re-tune nprobe
**Arjun:** How would we even know recall dropped, with no ground truth in production?

**Maya:** Sample real queries, compute their exact top ten offline with a flat scan, and compare. Track it per segment, by category or tenant, because a global average hides the segment that drifted, just like the launch categories hid the problem here. Also alert on list size skew and run a golden query set every hour.

**Arjun:** Index for speed, measure for truth, retrain when the data moves.

**Maya:** That's it. The main page links to the vector ANN index pattern in Go.
