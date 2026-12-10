# Scenario: The Support Chatbot Makes Things Up

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the chatbot hallucinates scenario. This is the script of the narrated video; [the main page](README.md) has the full incident write-up and the Go code.*

## The bot that invented a discount
<!-- show: title -->
**Arjun:** Maya, our support chatbot has been live for a week and the agents are cleaning up after it. It tells customers they have fourteen days to return an item. The policy has said thirty since March. It handed out a twenty per cent discount code that nobody ever created. And it quotes free shipping over thirty-five dollars, when the help centre says fifty.

**Maya:** And customers act on it, get refused at the warehouse or at checkout, and say "your own bot told me so".

**Arjun:** Exactly. It's a general-purpose language model with no access to our documents.

**Maya:** Then it can only answer from memory. Whatever it absorbed in training: the old returns window, an old shipping threshold, and a plausible-sounding discount code. And none of it carries a citation, so nobody can check it.

## The first fix that didn't work
<!-- show: points -->
- Retrieval-augmented generation over the help centre
- Articles cut into fixed twelve-word chunks
- Top three nearest chunks pasted into the prompt
- Still mostly wrong, now with citations that look checked
**Arjun:** We already tried the obvious fix. Retrieval-augmented generation. We split the help centre into twelve-word chunks, embedded them, retrieved the three nearest to each question and pasted them into the prompt. It's still wrong most of the time.

**Maya:** What do the wrong answers look like now?

**Arjun:** They come with citations, but the cited passage is about something next door. Refund timing instead of the return window. A shipping surcharge instead of the free-shipping threshold. And it never says "I don't know". Ask about a student discount and it quotes the loyalty-points policy.

**Maya:** That's worse in one way. A citation makes a wrong answer look checked.

## Why naive retrieval failed
<!-- show: points -->
- Twelve-word windows cut straight through sentences
- The answer and the words describing it land in different chunks
- Recall at three was only a quarter
- Dense-only scoring on fragments misses exact policy terms
**Arjun:** But retrieval should find the right document. Why doesn't it?

**Maya:** Because the chunks are too small to hold an answer. Fixed twelve-word windows cut through sentences. The chunk containing "within thirty days of delivery" isn't the chunk containing "return window". So a question about returns pulls in fragments that share its words but not its answer. The offline evaluation shows the answer passage is in the top three for only a quarter of questions.

**Arjun:** And the retrieval method itself?

**Maya:** Dense-only scoring on text that short ranks by a few overlapping words, and it has nothing to catch exact policy terms like restocking or instalments, which keyword search matches directly.

## No way to say "I don't know"
<!-- show: points -->
- No relevance threshold, so every question gets an answer
- Out-of-scope questions get the nearest passage quoted back
- When nothing matches, the model falls back to memory, uncited
**Arjun:** And refusing? Why does it never refuse?

**Maya:** Because nothing in the system lets it. There's no relevance threshold and nothing checks the answer. An out-of-scope question just gets the nearest passage quoted back. And when nothing in the context matches at all, the model falls back to memory with no citation. In the demo, the weather question gets "Yes, that is covered by our standard customer policy."

## The fix, layer by layer
<!-- show: points -->
- Chunk by heading, keeping title and section with each chunk
- Hybrid retrieval: BM25 plus dense, fused by reciprocal rank
- Top three inside a 150 token prompt budget
- Refusal gates, required citations and a groundedness check
**Arjun:** So what does the fixed pipeline look like?

**Maya:** Five changes. First, chunk by Markdown heading, keeping "title, section" with each chunk. Each chunk is now one whole policy section, so the answer and the words describing it stay together. Recall at three goes from a quarter to ninety-six per cent. Second, hybrid retrieval: BM25 keyword search plus dense search, fused with reciprocal rank fusion, which only needs ranks, so there's no need to calibrate two score scales.

**Arjun:** And the prompt?

**Maya:** Third, the top three inside a one hundred and fifty token budget, so lower-ranked distractors are dropped. With a two hundred and fifty token budget, accuracy was actually worse. Fourth, refuse when retrieval found nothing relevant: dense similarity below a quarter, or the best passage covering less than forty per cent of the question's keyword weight. Fifth, number the passages, require citations, and reject any answer whose sentences aren't copied from the passage they cite.

## What the Go simulation shows
<!-- show: points -->
- One fake model; only the system around it changes
- Model memory: 0 of 48 correct. Naive RAG: 9. Fixed: 36
- Out-of-scope refused: 0 of 8, 0 of 8, then 6 of 8
- Uncited or ungrounded answers in the fixed run: zero
**Arjun:** How does the repo test this without a real model?

**Maya:** All three designs share one deterministic fake model. It quotes the context sentence that best matches the question and cites it. When nothing shares a word with the question, it answers from a small training memory: fourteen days, thirty-five dollars, and an invented code. It never refuses on its own. Then three systems wrap it: model memory with no context, naive RAG, and the fixed pipeline.

**Arjun:** And the scores?

**Maya:** Fifty-six questions, forty-eight answerable and eight out of scope. Model memory gets none right. Naive RAG gets nine. Fixed gets thirty-six, seventy-five per cent, and refuses six of the eight out-of-scope questions. Asked about a student discount, it now says "I don't know" instead of inventing a code.

## What it costs
<!-- show: points -->
- Three answerable questions are now refused
- Prompts grow from 8 tokens to 111, about fourteen times
- Eleven answers are grounded, cited and still wrong
- Groundedness proves the source, not that it answers the question
**Arjun:** Seventy-five per cent with recall at ninety-six. Where did the rest go?

**Maya:** Retrieval is an upper bound, not a guarantee. Some answers quote a real sentence from a retrieved chunk, just not the one that answers the question. Asked how long the sofa warranty is, it quotes the one-year warranty on lamps and electronics. Eleven shipped answers are grounded, cited and wrong. Groundedness only shows a sentence came from its cited passage, not that it answers the question.

**Arjun:** And the refusals?

**Maya:** Three answerable paraphrases get refused, like "how many days do I have to send something back", because nothing ties "send back" to "return". Turning the coverage gate off cuts that to one, but then only two out-of-scope questions are refused. And every prompt grows from eight tokens to one hundred and eleven.

## Follow-up questions
<!-- show: points -->
- Fine-tuning bakes in today's policy and gives no citation
- Set refusal thresholds on an eval set that includes unanswerable questions
- Catch grounded-but-wrong answers with an answer-relevance check
- Re-index on change and delete superseded chunks
**Arjun:** Wouldn't fine-tuning the model on the help centre be simpler?

**Maya:** It bakes in today's policy, which goes stale on the next change, just like training did. And it gives no citation to check. Fine-tuning helps with tone and format, not with facts that change. For grounded but wrong answers, you need an answer-relevance check, usually a second model call, plus offline evaluation and a feedback loop from the "this didn't help" button.

**Arjun:** And stopping the old fourteen day policy from creeping back in?

**Maya:** Re-index when documents change, delete superseded chunks rather than keeping both versions, and keep an effective date on each chunk so stale ones can be filtered out.

## What to remember
<!-- show: points -->
- A bare model answers from stale memory with no citation
- Chunk by section so the answer stays with its context
- Hybrid retrieval and a tight prompt budget beat more context
- Refuse when nothing relevant was found, and check every citation
**Arjun:** So: the model alone answers from memory, tiny chunks hid the answers, and nothing let it say "I don't know". The fix is whole-section chunks, hybrid retrieval, a refusal gate and checked citations.

**Maya:** That's it. And measure end-to-end accuracy, not just retrieval recall, on a question set that includes questions you want refused. That's the only way to tune the trade between wrong answers and false refusals.
