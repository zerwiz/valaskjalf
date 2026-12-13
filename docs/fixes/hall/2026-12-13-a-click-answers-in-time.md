# 2026-12-13 — a click answers in time, so a tunnel never cuts it

**Component** hall (`server.py`, `static/hall.js`, `valaskjalf.env.example`) · **Errand** act-answers-in-time

## What was wrong

The hall is often reached through a Cloudflare tunnel. Cloudflare answers **524** when the origin is silent for about
125 s. A click (`POST /api/act`) and a council line (`POST /api/room/say`) held their request until the door behind
them finished:

- a PR merge reads the PR (up to 30 s) and then merges (up to 120 s);
- an acclaim can take up to 120 s;
- a council line hands each named seat its wake one after another, each up to 60 s;
- writes run one at a time, so a second click waits behind the first.

Any of these could pass 125 s. The person then saw an error while the work went on, and the answer was lost.

## What changed

- `answer_in_time()` runs the click in the background. If the click ends within `VALASKJALF_ACT_WAIT_SECONDS`
  (45 by default), its answer is returned as before. If not, the request answers **202** with a job.
- `GET /api/job?id=<job>` answers 202 while the job runs, then the click's own answer. A job is kept for an hour,
  and the operator's gate guards it like every other route.
- `hall.js`: `post()` follows a 202 with a job by asking every two seconds, so every caller gets the final answer
  exactly as before.
- The setting is named in `valaskjalf.env.example`.

The event stream was already safe: it sends a keep-alive every 15 s, unbuffered and never transformed.

## Proof

- `tests/test_hall.py`: a click that takes 1 s, with the wait set to 0.3 s, answers 202 at once. Its job is 202
  while the click runs, then carries the click's answer. An unknown job is 404, a stranger is refused, and a quick
  click answers 200 as before.
- Every test in `tests/` passes, and so do the gates.
