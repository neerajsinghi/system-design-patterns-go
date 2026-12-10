# Semantic Cache

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the semantic cache pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## A cache that never hits
<!-- show: title -->
**Arjun:** Maya, our help desk bot answers the same twenty questions all day, so I put a cache in front of the model, keyed by the prompt. The hit rate is terrible. What did I do wrong?

**Maya:** Nothing in the code. People rarely phrase a question the same way twice. How do I reset my password, forgot password how to change it, and pwd reset pls are one question with three cache keys. In the example, two thousand support questions contain one thousand eight hundred seventy six distinct strings, and an exact match cache saves just six per cent of model calls.

**Arjun:** And every miss costs us.

**Maya:** Twice over: the token bill, and close to a second of latency for the user. The fix is to cache by meaning instead of by text. That's a semantic cache.

## How a lookup works
<!-- show: diagram 1 -->
**Maya:** Follow the diagram from the top. A prompt arrives with its tenant. First we try the exact tier: a plain map lookup on tenant plus lightly normalised text. It's cheap and has no risk of a wrong match.

**Arjun:** And on a miss?

**Maya:** We embed the prompt into a vector, so prompts with similar meaning point in a similar direction. Then we find the nearest neighbour among this tenant's entries only. If the cosine similarity is at least the threshold and the entry hasn't expired, we return its answer.

**Arjun:** Otherwise we call the model.

**Maya:** Right, and then the bottom of the diagram matters. The model call reports whether its answer is cacheable. If yes, we store the prompt, vector and answer with a TTL, evicting the least recently used entry if we're full. If the answer is user specific, we return it without storing.

## Why user-specific answers stay out
<!-- show: points -->
- Where is my order is about this user, not the next one
- The tenant is part of the key, not a filter applied later
- Answers go stale: TTLs and flush on content deploys
- Max entries with LRU eviction keeps memory bounded
**Arjun:** Why not cache everything? The model already did the work.

**Maya:** Because where is my order produces an answer about this user's order. Hand it to the next user and you've leaked private data. Same idea across customers: one tenant's answers may mention their products and policies, so the tenant is part of the key. In this code, a lookup for tenant B never even iterates over tenant A's vectors.

**Arjun:** Doesn't isolation cost hit rate?

**Maya:** It does. Identical questions from different tenants are cached separately. That's the price of making cross customer leaks structurally impossible. And remember staleness: a cached answer can outlive the policy it describes, so tie the TTL to how often the source content changes.

## The threshold is the whole game
<!-- show: points -->
- Exact match: 6 per cent hits, no wrong answers
- Semantic at 0.90: 39 per cent hits, no wrong answers
- Semantic at 0.80: 58 per cent hits, 40 wrong answers
- Semantic at 0.70: 75 per cent hits, 158 wrong answers
**Arjun:** So I just pick a threshold. How low can I go?

**Maya:** Look at the example. At zero point nine zero, the hit rate is about thirty nine per cent with zero wrong answers, about thirty five per cent fewer model calls than the exact cache. At zero point seven zero, the bill drops to about a quarter of no cache, but one hundred fifty eight of two thousand users, eight per cent, get the answer to a different question.

**Arjun:** What kind of wrong?

**Maya:** The printed examples include turn on two factor auth being answered with the steps for turning it off. Opposite requests are about the same thing, so they embed close together. Cheaper and wrong is not a win for a support bot.

**Arjun:** Will a real embedding model fix that?

**Maya:** It gets a much higher hit rate at the same false hit rate, but it shares the core weakness. You still tune the threshold on labelled data, per domain and per embedding model, and re-measure when either changes.

## What the Go demo does
<!-- show: points -->
- A toy hash embedder stands in for a real embedding model
- New takes an embedder function and a threshold
- Lookup returns the answer, its source and the matched prompt
- Get Or Compute stores only answers marked cacheable
**Arjun:** What does the repo's code look like?

**Maya:** New Hash Embedder is a toy embedding. It lower cases, strips punctuation, applies optional stopwords and synonyms, then hashes each word and its character trigrams into a fixed size vector. It needs no model or network. Embedder is just a function from string to vector, so a real model client plugs in the same way.

**Arjun:** And the cache itself?

**Maya:** New takes the embedder and a threshold, with options for TTL, max entries and the exact key. Lookup returns the response, whether it came from the exact tier, the semantic tier or a miss, the similarity, and the matched prompt, which is what you log when debugging a wrong answer. Get Or Compute does lookup, model call and store. Stats even counts false hits when the query carries a known label.

## Limits of this version
<!-- show: points -->
- Brute-force scan: fine up to tens of thousands of entries
- No request coalescing: concurrent misses each call the model
- Production caches live in a shared store, not process memory
- Provider prompt caching is a different thing
**Arjun:** Would you ship this as is?

**Maya:** No. Lookup is a brute force scan of dot products, fine up to tens of thousands of entries per tenant. Beyond that, use an approximate nearest neighbour index. There's no request coalescing, so concurrent misses for the same question each call the model. And production would use a shared store like Redis or a vector database.

**Arjun:** Isn't this what provider prompt caching already does?

**Maya:** No. Prompt caching reuses the model's computation of a repeated prompt prefix, like a long system prompt. The model still runs and writes a fresh answer, and it needs an exact prefix match. A semantic cache skips the model entirely. They combine well: prompt caching makes misses cheaper, semantic caching makes them rarer.

## When not to use it
<!-- show: points -->
- Answers depend on account data, history or private documents
- Prompts are long and unique, like code review
- A wrong answer is costly, or intents are opposites
- Answers must reflect real-time data
**Arjun:** When should I stay away from it?

**Maya:** When answers depend on who is asking, when prompts are long and unique, like summarising a given document, when a wrong answer is costly, like medical, legal or financial advice, and when answers must reflect real time data. In mixed workloads, cache only the routes you've labelled and measured.

## What to remember
<!-- show: points -->
- Cache by meaning, with an exact tier first
- Key by tenant; never cache user-specific answers
- The threshold trades cost for wrong answers
- Count false hits on labelled data before lowering it
**Arjun:** Exact tier first, then nearest neighbour within the tenant, store only what's safe to share, and tune the threshold with real labels.

**Maya:** That's it. And put it in front of a model router: the cache makes calls rarer, and the router makes the remaining ones cheaper.
