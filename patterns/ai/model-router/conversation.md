# Model Router (LLM Cascades)

*A conversation between Maya, a senior engineer, and Arjun, a backend engineer, about the model router pattern. This is the script of the narrated video; [the main page](README.md) has the full pattern and the Go code.*

## The bill that keeps growing
<!-- show: title -->
**Arjun:** Maya, our support assistant launched on the biggest model because that's what the prototype used. Traffic doubled last month and so did the bill. Finance is asking why a user saying hi costs the same as a code review.

**Maya:** Because it does. Every request pays large model prices for input and output tokens, so cost grows in a straight line with traffic. And large models generate tokens more slowly, so that hi waits just as long as the hard question.

**Arjun:** Then let's move everything to the small model. Problem solved.

**Maya:** The bill gets tiny, and the hard ten per cent of requests, things like multi-step reasoning, code and tool use, are mostly wrong. Most of your traffic is easy, though: greetings, opening hours, ticket classification. The trick is to give each request the cheapest model that should handle it well. That's a model router.

## How a request flows
<!-- show: diagram 1 -->
**Maya:** Follow a request from the left. First the router checks the tenant's budget for today. If it's fine, we trim the conversation history and estimate tokens. Then we score the request with cheap local features: prompt length, words like explain why or compare, how many questions, whether tools are needed, how deep the conversation is.

**Arjun:** Is the scoring another model call?

**Maya:** No, it's microseconds of CPU. The score goes into a routing table with ascending thresholds. Below zero point two five goes to small, below zero point five five goes to medium, anything else goes to large.

**Arjun:** And those arrows from small to medium, and medium to large?

**Maya:** That's the cascade. Every model below the top returns a confidence with its answer. If confidence is below zero point seven, the request is retried on the next tier up. Then the answer comes back and the cost is charged to the tenant's budget.

## The catch with escalation
<!-- show: points -->
- An escalated request pays for both calls, and waits for both
- Escalation only pays off when it is rare
- A confidently wrong small model is never escalated
- Real model confidence is noisier than the fake models here
**Arjun:** If a request escalates from small to large, do I pay twice?

**Maya:** Yes. Both calls are paid for, and the latency adds up too, because a cascade is sequential. So escalation only makes sense when it's rare. If half your requests escalate, you've built an expensive way to call the large model.

**Arjun:** And if the small model is wrong but sure of itself?

**Maya:** Then nothing catches it. That's the hard limit of this approach. The README is honest about it: the fake models in the demo are calibrated, meaning their confidence tracks their real chance of being right. Real model confidence, from token log probabilities, self rating or a verifier model, is noisier and often overconfident, so a real threshold catches fewer mistakes.

## Budgets and fewer tokens
<!-- show: points -->
- Past the soft limit: downgrade to the cheapest tier, no escalation
- Past the hard limit: reject until midnight UTC
- Keep the last N turns, replace older ones with a summary
- Concurrent requests can overshoot the hard limit slightly
**Arjun:** What stops one tenant from running up a huge bill in a day?

**Maya:** A per tenant daily budget with two limits. Past the soft limit, every request goes to the cheapest tier and never escalates. Past the hard limit, requests are rejected. The counter resets at midnight. So a runaway tenant gets degraded service instead of a surprise invoice.

**Arjun:** Is the check exact?

**Maya:** Not quite. It checks before the call and charges after, so concurrent in flight requests can each overshoot the hard limit by one request. Production systems either accept that or reserve an estimated cost up front. The other lever is token reduction: keep the last few turns and replace older ones with a summary. In the real world that summary costs a cheap model call and should be cached.

## What the Go demo does
<!-- show: points -->
- New takes models cheapest first and strictly ascending thresholds
- Options add escalation, a budget, history limit or a custom scorer
- Route returns a Result with every attempt, cost and latency
- FakeModel is deterministic, seeded by request ID and model name
**Arjun:** Walk me through the Go code.

**Maya:** You call New with a list of models, cheapest first, and one fewer threshold than there are models. A score exactly on a threshold goes to the higher tier. Options like With Escalation, With Budget and With History Limit switch the features on. Model is an interface with a name, pricing and a Complete method.

**Arjun:** And Route gives me what?

**Maya:** A Result: the tier the table picked, the tier that actually answered, every attempt, and total cost and latency summed across attempts. Estimate Tokens is just characters divided by four, good enough for routing, not for billing. The Fake Model decides correctness from a hash of the seed, request ID and model name, so runs are repeatable with no shared random state.

## The numbers from the example
<!-- show: points -->
- Always large: about 19 dollars, 94.6 per cent correct
- Routed: 30 per cent of the cost, 86.7 per cent correct
- With escalation: 45 per cent of the cost, 90.9 per cent correct
- Trimming to 4 turns brings that down to 39 per cent of the cost
**Arjun:** Does it actually save money?

**Maya:** The example sends five thousand synthetic requests, mostly easy. Always large costs about nineteen dollars with ninety four point six per cent correct. Routing alone keeps thirty per cent of the cost, but drops to eighty six point seven per cent. Most of that loss is misrouting, like long summarise this thread requests with no reasoning keywords, which score as easy.

**Arjun:** And escalation wins some of it back?

**Maya:** It retries about nine per cent of requests, costs fifteen more points, and recovers half the lost quality. On hard requests it matches always large exactly. The remaining gap is easy requests the small model got wrong confidently. Trimming history then cuts cost from forty five to thirty nine per cent.

## When not to use it
<!-- show: points -->
- Almost every request is hard: little to route
- You cannot measure quality per tier offline
- One wrong answer is very expensive: medical, legal, financial
- Low traffic: the engineering costs more than it saves
**Arjun:** When would you skip all this?

**Maya:** When almost every request is hard, there's nothing cheap to route to. When you can't evaluate quality per tier on a labelled sample, you won't know what routing costs you. When one wrong answer is very expensive, like medical or legal advice, the large model's accuracy is worth any price. And at low traffic, the engineering effort costs more than it saves.

**Arjun:** And are real routers hand weighted like this one?

**Maya:** Rarely. Real routers are usually classifiers trained on labelled or preference data, and thresholds drift as models and traffic change. So routing needs ongoing evaluation, not a one time tune.

## What to remember
<!-- show: points -->
- Score cheaply, send each request to the cheapest capable tier
- Escalate on low confidence, but only if escalation is rare
- Per tenant budgets turn runaway spend into degraded service
- Keep measuring quality: misroutes are silent
**Arjun:** So: score cheap, route to the smallest model that will do, climb only when unsure, and cap each tenant's spend.

**Maya:** That's it. And remember misrouted prompts get a worse answer silently, so measure quality per tier. Put a semantic cache in front, because the cheapest model call is the one you skip.
