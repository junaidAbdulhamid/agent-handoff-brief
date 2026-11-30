# X post draft

Do not post this for me. The numbers are copied from `results/metrics.json` for this run.

The cloud agent GitHub token cannot create repositories (`createRepository` returned `Resource not accessible by integration`). Create the public repo and push `main` before posting, or these links 404:

https://github.com/junaidAbdulhamid/agent-handoff-brief

X counts a URL as 23 characters. Raw character counts are below so you can see the fit before you post.

## Post 1 (197 characters)

Someone asked if @romaromahq can switch agents halfway through a task. I built a handoff brief: the task log boiled down for the next agent.

https://github.com/junaidAbdulhamid/agent-handoff-brief

## Post 2 (232 characters)

Measured on 6 scripted multi-step tasks, cl100k tokens. Brief handoff: 6/6 success, 0 redone steps, 3262 tokens. Cold restart: 6/6, 19 redone steps. Full transcript: 6/6, 0 redone steps, 26951 tokens including simulated tool output.

## Post 3 (217 characters)

A 1024-token tail of the raw log: 6/6 success, 19 redone steps. That slice was simulated tool output, so finished steps were not in it. Structured event logs were 3535 tokens for the same 6/6 and 0 redone steps. @jans
