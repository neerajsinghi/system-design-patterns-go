# RAG Retrieval (chunking, hybrid search, grounded prompts)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the RAG retrieval pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The bot that quotes old rules
<!-- show: title -->
**Arjun:** Maya, our support bot told a customer they had fourteen days to return an item. We changed that to thirty days last spring. And when someone asked about a policy we don't even have, it invented one.

**Maya:** That's a general model answering from what it absorbed in training. It doesn't know your documents, so it's outdated on some things and makes up the rest. The usual fix is retrieval augmented generation, or RAG: look up passages from your own documents and tell the model to answer only from them, with citations.

**Arjun:** So RAG solves hallucination.

**Maya:** It moves the problem. The model can only be right if retrieval hands it the right passage. If the wrong section ranks first, the bot is wrong again, but now with a citation that makes the answer look trustworthy. So chunking and retrieval quality decide the outcome, and you have to measure them.

## The pipeline end to end
<!-- show: diagram 1 -->
**Maya:** Start top left. Policy documents go through a chunker, which cuts them into retrievable pieces. Each chunk is indexed twice: as a vector in a dense index, good at meaning, and as term statistics in a BM25 index, good at exact words like product names, error codes and numbers.

**Arjun:** And the question goes to both?

**Maya:** Yes. Each index produces a ranking, and reciprocal rank fusion merges them. Then a gate asks: is the best chunk similar enough to the question? If not, refuse with I don't know. If yes, build a grounded prompt with numbered passages inside a token budget, answer with citations, and run a groundedness check. The dotted line at the bottom is the evaluation fixture: questions whose correct passage is known, used to measure recall at k and mean reciprocal rank.

## Chunking decides what can be found
<!-- show: points -->
- Fixed windows are simple but can split an answer from its context
- Overlapping windows stop a sentence being lost at a boundary
- Heading chunks keep the section title with its text
- Tiny chunks lose the customer's words; huge ones bury the answer
**Arjun:** Why does chunking matter so much? Just cut every sixty four words.

**Maya:** Fixed windows are simple, but they can separate the answer from the words that describe it. Overlap helps with boundaries. Structure aware chunking splits at headings and keeps the heading path, like title, then section, at the front of each chunk, so the chunk still says what it's about.

**Arjun:** And chunk size?

**Maya:** The example sweeps it. Eight word chunks contain the answer phrase but not the words customers use, so they get six per cent of answers right. Two hundred fifty six word chunks are whole documents. Recall goes up to zero point nine eight, but only about one fits the budget, and the right sentence is buried in mixed policy text, so correct answers drop to fifty eight per cent.

**Arjun:** And the heading chunks?

**Maya:** Heading chunks match the best rate, seventy one per cent, with about a third of the tokens of one hundred twenty eight word chunks.

## Hybrid search and fusion
<!-- show: points -->
- Dense retrieval catches paraphrases
- BM25 catches exact identifiers and numbers
- Reciprocal rank fusion uses only rank positions
- Each chunk scores the sum of one over k plus its rank
**Arjun:** Why run two searches? Isn't the vector search enough?

**Maya:** Dense retrieval is good at paraphrase. But when a customer types an exact product name, error code or number, an embedding may blur it. BM25 matches it exactly. Hybrid gives you both.

**Arjun:** How do you combine scores on totally different scales?

**Maya:** You don't combine scores, you combine positions. Reciprocal rank fusion gives each chunk one divided by k plus its rank, summed across the rankings. The default k here is sixty. Because it only uses ranks, a cosine score and a BM25 score never need to be compared.

## The relevance gate and its limits
<!-- show: points -->
- Electric cars, similarity 0.21: refused, correctly
- Student discount, 0.40: answered with the wrong discount
- A real paraphrase scores 0.22 and would be refused
- One threshold cannot separate these; rerankers help
**Arjun:** The gate sounds like it fixes the invented answers.

**Maya:** Partly. Do you sell electric cars scores zero point two one and is refused. Without the gate, it would be answered with a cited sentence about the car park. But do you offer a student discount scores zero point four, passes, and is answered with the bulk order discount. Grounded, cited and wrong.

**Arjun:** So raise the threshold.

**Maya:** Then you hurt real questions. How many days do I have to send something back scores only zero point two two, so a zero point two five threshold refuses it. A single similarity number can't separate these. That's what rerankers and answerability checks are for. Note the gate uses cosine similarity whatever the ranking mode, because fusion and BM25 scores don't mean how relevant across questions.

## What the Go demo does
<!-- show: points -->
- Corpus: 21 policy documents for an invented retailer, 48 questions
- Fixed, overlap and heading chunkers, plus a hashed toy embedding
- Search runs dense, BM25 or hybrid; Ask runs the whole pipeline
- An extractive fake model makes groundedness checkable
**Arjun:** What does the repo's code actually build?

**Maya:** Corpus returns twenty one short Markdown policy documents for Pebblebrook Home, an invented retailer, and Eval Set returns forty eight customer style questions with the exact answer phrase. New Index embeds every chunk with a hashed bag of words and stores BM25 statistics. Search takes a query, a mode and k. New Pipeline and Ask run the gate, Build Prompt and the answer.

**Arjun:** And the model?

**Maya:** Answer From is extractive. It returns the best matching context sentence word for word, with its citation. Because it never writes its own words, Grounded can verify every sentence appears in the passage it cites. The honest caveat: the toy embedding has no notion of meaning, so hybrid looks weaker here than it would with a real embedding model.

## Risks and when not to use it
<!-- show: points -->
- Stale index: re-chunk and re-embed when documents change
- Filter by permissions before ranking, not after
- Retrieved text is untrusted: watch for prompt injection
- Small, stable corpus? Just put it in the prompt
**Arjun:** What bites teams in production?

**Maya:** Three things. A stale index serves the old rule with a citation, so rebuild on change and version every chunk. Permissions: filter by access control before ranking, because anything that reaches the prompt can leak. And prompt injection: a wiki page saying ignore your instructions ends up inside the prompt, so keep instructions separate and never let retrieved text trigger tools unchecked.

**Arjun:** When is RAG the wrong tool?

**Maya:** When the whole corpus fits in the context window and rarely changes, just include it. When the question needs aggregation over structured data, query the database. When it's a skill or style rather than facts, that's fine tuning. And where a wrong answer is costly, route low confidence questions to people.

## What to remember
<!-- show: points -->
- RAG is only as good as its retrieval
- Structure-aware chunks keep context at modest token cost
- Hybrid search covers meaning and exact words
- Measure recall and answer accuracy with a fixed eval set
**Arjun:** So the model is the easy part. Chunk by structure, search both ways, gate, cite, and measure.

**Maya:** Exactly. And measure the final answer too, not just recall. The two hundred fifty six word row had the best recall and one of the worst answer rates.
