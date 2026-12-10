# Scenario: The LLM Bill Grows Faster Than Usage

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the LLM bill explodes scenario. This is the script of the narrated video; [the main page](README.md) has the full walkthrough.*

## Ten times the users, worse than ten times the bill
<!-- show: title -->
**Arjun:** Maya, our AI support assistant is a hit. Tenants embed it in their help centres and usage went up ten times in a month. But the LLM invoice went up more than ten times, and finance wants us to cut spend by seventy per cent without making answers worse. How does cost grow faster than usage?

**Maya:** When cost per request goes up as you grow, it usually means each request is getting more expensive, not just more frequent. So before touching anything, let's look at what a single request actually sends.

## Reading the logs
<!-- show: points -->
- Input tokens in the thousands for a dozen-word question
- The same twenty intents in endless phrasings, each a full model call
- One tenant spent a month's allowance in a single day
- Spend at a steady rate no human produces
**Arjun:** I pulled a few. The user's question is a dozen words, but input tokens are in the thousands.

**Maya:** So most of the bill is context, not questions. What are people asking?

**Arjun:** The same few things, over and over. Reset my password, how can I reset my password, every variation you can imagine. And each one shows a full model call.

**Maya:** And the spend chart per tenant?

**Arjun:** One tenant is a wall. A whole month's allowance in one day, at a perfectly steady rate.

**Maya:** That's not people. That's a bug in their integration, a ticket system stuck in a retry loop, resending a growing thread every three seconds.

## Four root causes
<!-- show: points -->
- One model for everything, the largest and priciest
- System prompt and full history resent on every turn
- No reuse: every paraphrase pays for a fresh answer
- No per-tenant limit; the only option was a global kill switch
**Maya:** There are four causes. First, every request goes to the largest model. What are your opening hours pays large model prices, when a model a thirtieth of the price answers it about as well.

**Arjun:** Second, the context.

**Maya:** Right. The long system prompt and the whole conversation are resent on each call, so the twentieth message of a chat costs several times the first. A conversation's cost grows faster than its length. Third, there's no reuse: answers to common questions are thrown away. And fourth, nothing limits one tenant. The only alternative anyone had was a global kill switch that would take every tenant down.

## The fix: cache and route
<!-- show: points -->
- Semantic cache: look common questions up by meaning first
- Never cache answers that read the user's account
- Model router: send each miss to the cheapest tier its score allows
- Escalate to the next tier when confidence is below 0.8
**Maya:** The fix uses two patterns, semantic cache and model router. The cache looks up common questions by meaning before calling any model. Answers that read the user's account are flagged as not cacheable, so one user's order details can never be served to another.

**Arjun:** And anything the cache misses?

**Maya:** Goes to the router, which picks the cheapest tier its complexity score allows: small, medium or large. If the model's confidence comes back below zero point eight, it retries on the next tier. In the demo the large model answered four hundred and three requests instead of all four and a half thousand. A hundred and twelve escalations paid for two calls, which cost twenty eight cents in total.

## Picking the cache threshold
<!-- show: points -->
- Threshold chosen from 500 labelled prompts, target 1 per cent wrong
- At 0.80: 2.9 per cent of cache answers were for the wrong question
- At 0.85: 20 per cent answered from cache, none wrong in calibration
- Upgrade matched downgrade because the toy embedder sees words
**Arjun:** How do you decide when two questions are similar enough?

**Maya:** From labelled data, not by gut. The fixed run sweeps thresholds over five hundred labelled prompts and picks the lowest one where at most one per cent of cache answers are for the wrong question. That's zero point eight five, answering about twenty per cent from cache.

**Arjun:** Lower thresholds would hit more often, though.

**Maya:** And return the wrong thing. At zero point eight one, upgrade subscription please matched the cached answer for steps to downgrade subscription. Turn on two factor matched turn off the notifications. The toy embedder sees shared words, not meaning. Even at the chosen threshold, production traffic got three false hits, which is within the target.

## Trim history and cap each tenant
<!-- show: points -->
- Send the last 4 turns plus a 60-token running summary
- Input tokens per request fell from 2,760 to 888
- Per-tenant daily budget: downgrade past 1.50 dollars, reject past 1.75
- The looping tenant stopped at 1.75 dollars instead of 53
**Maya:** For context, the router's Trim History sends only the last four turns plus a sixty token running summary, folded by the small model when turns leave the window. Input tokens per request fell from two thousand seven hundred and sixty to eight hundred and eighty eight.

**Arjun:** And the runaway tenant?

**Maya:** A per tenant daily Budget. Past one dollar fifty, that tenant is downgraded to the small model with no escalation. Past one dollar seventy five, the gateway rejects. The loop stopped at one seventy five instead of fifty three dollars, and no other tenant was touched.

**Arjun:** But that tenant's real users got refused too.

**Maya:** Yes. Once over budget, the gateway can't tell the loop from real visitors. Better is detecting the loop itself: limit per API key or per conversation, or reject a request that repeats the last one. The budget stays as the backstop.

## What the Go demo does
<!-- show: points -->
- Six tenants, 110 conversations each, one simulated day
- Deterministic Fake Model tiers: small, medium and large
- Total cost: 72.70 dollars broken, 6.72 dollars fixed
- Quality drops 1.4 points; p50 latency from 3.3 seconds to 578 ms
**Arjun:** How does the repo test all this without a real model?

**Maya:** It simulates six tenants with a hundred and ten conversations each over one day, with common questions, account questions and hard troubleshooting ones, plus the looping integration. The models are the router pattern's deterministic Fake Models, and the outcome is a hash of the request ID, so both runs face the same coin flips. The cache uses the Hash Embedder and Get Or Compute with the cacheable flag.

**Arjun:** And the bottom line?

**Maya:** Total cost falls from seventy two dollars seventy to six dollars seventy two, about nine per cent. Well behaved tenants pay twenty six per cent of before. Quality drops one point four points, mostly because the small model is slightly worse on easy questions and a wrong cached answer repeats. Median latency falls from three point three seconds to five hundred and seventy eight milliseconds.

## What to remember
<!-- show: points -->
- Cost per request rising with usage means requests are getting fatter
- Route to the cheapest model that can answer; escalate on low confidence
- Trim history and cache by meaning, tuned on labelled data
- Per-tenant budgets contain one tenant's bug
**Arjun:** If finance wants seventy per cent tomorrow, what do I pull first?

**Maya:** Routing. It's a config change with a measurable quality cost, and the large model is about thirty three times the small one's input price. Then trim history, which is pure token reduction. The cache comes last, because it needs labelled data and the most care. And add per tenant budgets so one bug never becomes everyone's outage.

**Arjun:** Cheaper model, shorter context, reuse answers, and a budget per tenant.

**Maya:** That's it. The main page has the full numbers and the semantic cache and model router patterns in Go.
