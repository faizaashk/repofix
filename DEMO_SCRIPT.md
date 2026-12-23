# 90-second portfolio walkthrough

1. **0–10 s:** Explain the user problem: investigating a bug across an unfamiliar repository.
2. **10–25 s:** Select Mistral mode and enter a reproducible issue. Use pre-recorded real output if rate limits interrupt a live demo; label it accurately.
3. **25–45 s:** Show cited source lines and the trace. Explain BM25 retrieval, the bounded action loop, and deterministic validation.
4. **45–65 s:** Review the proposed patch and generated test. Run Docker verification; show failure before the patch and success after.
5. **65–80 s:** Export the review bundle. Explain that publication requires explicit approval.
6. **80–90 s:** Show the evaluation comparison. Report the actual dataset, model, success rate, latency, and token use. Include a failure and what you learned.

Do not present the included scripted shop examples as Mistral results. Do not claim held-out performance from the three synthetic smoke cases.
