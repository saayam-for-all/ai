# Launch capacity, explained simply

Issue: [saayam-for-all/ai#277](https://github.com/saayam-for-all/ai/issues/277)

One person asking for help makes this repo call Groq several times. Groq's free plan only allows a small number of those calls per model per day. Issue #277 is about making a busy launch still work on that small allowance: answer when we can, say "busy, try again" when we cannot, and never pretend a failure was a real answer.

## The allowance

Think of Groq as a library with two librarians who are good enough to use for real help requests:

- `gpt-oss-20b`, the smaller one
- `gpt-oss-120b`, the bigger one

Each librarian has their own daily allowance. It is not shared between them. On 14 December that allowance got much smaller: **10 questions a minute, and 100 questions a day, per model.** The issue was written when the limit was larger (about 1,000 a day). The code still has to live with the smaller number.

Almost every feature used to walk up to the smaller librarian first. The bigger one only got a question if the smaller one was already busy. So one librarian did almost all the work, hit the limit, and the other sat idle.

There used to be a third backup, Gemini. That backup is retired: it answers "this model is gone." A Preview model, `gpt-oss-safeguard-20b`, was also in the line, and it only allowed 3 questions a minute. Both are out of the chain on this branch.

## What one help request actually does

A person describes a problem. Before anyone sees a useful screen, this repo runs several separate Lambda jobs. Each one is its own trip to a librarian:

1. **Predict Category** reads the description and picks a category. The same endpoint can also suggest volunteer skills.
2. **Generate Subject** writes a short title for the request.
3. **Generate Answer** writes the reply in the chat.
4. **More Organizations** suggests groups that might help, near the person's location.

Someone else's service, outside this repo, also asks `gpt-oss-120b` to check for profanity. That call spends the same allowance.

So one finished help request is about four questions from this repo, plus that extra check. They all used to start on `gpt-oss-20b`. Three people asking for help in the same minute was enough to use up that model's 10-per-minute allowance.

## What the November test showed

On 23 November the team sent fake help requests at the dev services all at once.

With 1 or 2 requests in the same minute, everything answered in a few seconds. With 4 or 8, only 1 finished. The rest broke in specific, quiet ways:

- **More Organizations** came back as a 502. Its only backup was the retired Gemini model, which answers 404.
- **Predict Category** sat and waited. Groq said "try again in 13 seconds," and the client obediently waited, until the request hit its own time limit.
- **Generate Subject** gave up and used the start of the person's description as the title, and wrote that description into the logs. The screen looked like it had worked.
- **Generate Answer** was the one that held up, because it already knew how to try `gpt-oss-120b` next.

The scary part is the silent one. A 502 or a timeout is an obvious failure. A title that is just the first words of the description looks like success.

## What the code does now

The fallback lives in `utils/model_fallback.py`, in `run_model_chain`. Each service hands it a way to call a model and a way to decide "this answer is good enough." The chain tries the models in order, once each.

On this branch, that already means:

- Each call gives up after **5 seconds** and does **not** retry inside the Groq SDK. A "slow down" response moves on immediately.
- If a model says "I'm rate limited, wait N seconds," the Lambda remembers that and **skips that model** until the wait is over. It does not call again just to be told no.
- If Groq has already said this model is almost out of tokens for the minute, and this prompt is clearly bigger than what's left, the chain skips it too.
- If every model is skipped or rate limited, the service returns **503** with a body the screens can recognize:

  ```json
  {
    "error": "AI service is busy",
    "code": "AI_BUSY",
    "retryable": true,
    "retry_after_seconds": 15
  }
  ```

  `retry_after_seconds` uses Groq's hint when we have one, otherwise 15, and never more than 60 in the response.

- More Organizations still includes `organizations: []` in that busy response, so the aggregator does not crash on a missing list.
- A bad key or a model that returns garbage is still a **502**. Busy and broken stay different.
- Generate Subject no longer logs the person's description when it falls back.
- The shared chain in `config/model_routing.json` is only the two Groq models. Generate Subject uses that chain. More Organizations uses the same helper; its order (`gpt-oss-120b` then `gpt-oss-20b`) lives under `service_chains.search_orgs` in that file.
- The More Organizations prompt puts the fixed instructions first and the person's request last, so Groq can reuse the repeated part and those cached tokens do not count against the limit.
- Test, eval, and local runs can opt into NVIDIA via `MODEL_ROUTING_PATH=config/model_routing_nvidia.json`, `NVIDIA_PARAM_NAME` (or `NVIDIA_API_KEY` with `SAAYAM_LOCAL_MODEL_KEYS=1`), and an empty `GROQ_PARAM_NAME` so practice traffic fails closed instead of spending the dev allowance.

## What is still left

The librarians can now say "I'm busy" quickly, and they can cover for each other. The line is still badly arranged, and we still spend questions we do not need to spend.

- **Share the line.** Category, subject, and answer still start on the smaller model. Only More Organizations starts on the bigger one. Putting each service's order in config is partly done (`search_orgs`); deciding whether Generate Answer should also start on `120b` is still issue #375.
- **Ask less often.** Before calling Predict Category, check the synonyms files that navbar search already uses. If the words already match a category, skip the model. Remember the first chat answer for a few minutes so a refresh does not ask again. Remember organization results the same way. Cut long chat history so one request cannot eat the whole minute's token budget.
- **Remember a timeout for the rest of that one request.** If the smaller model already timed out while picking a category, do not ask it again two steps later in the same request. That is pull request #319, and it has to share the skip loop that already handles "busy" and "not enough tokens."
- **Wire NVIDIA on the test function.** The client and NVIDIA routing file are in the repo. The `ai-app-test` Lambda still needs the env vars and SSM parameter set outside this code, and someone still needs to confirm the old test Groq key is not on the same Groq account as dev.
- **Tell a person when the allowance is getting low.** Alarms on rate-limit errors, on fallbacks, and when a model passes about 70% of its daily tokens. That is issue #260. Nothing in the repo defines those alarms yet.
- **Run the burst test again** at 3 help requests in the same minute. Done means every call either answers or returns `AI_BUSY` quickly, and nobody gets a fake title or a 502 from a dead backup model.
- **The website** still has to notice `AI_BUSY` and use the paths it already has: the category picker, a typed subject, a "try again shortly" message. This repo can ship the busy response first. The screens keep their current behavior until the web app handles that code.

## Finish line

Three people can ask for help in the same minute. Each step answers, or comes back at once with "the AI is busy." Nothing fails quietly. Practice runs no longer spend the allowance the real site needs.
