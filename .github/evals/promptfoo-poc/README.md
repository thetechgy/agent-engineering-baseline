# Promptfoo skill evaluation proof of concept

**Decision: reject Promptfoo 0.128.0 as a replacement for the repository's
behavioral evaluation platform.** Keep the independent artifact and trial
admission checks. This release can grade saved prose and display paired
results. Its Codex providers lack a deterministic output-file assertion bound
to the trial. The offline file check works for this small schema, but the live
artifact must be collected and associated with the correct result. The native
rubric can also pass a reply with a missing score or verdict. The
[qualification record](EVIDENCE.md) covers the tests and the limits on this
decision. No fresh skill behavior or semantic grading accuracy was measured.

## Run the offline qualification

Use Linux x86-64 with Node.js 26.15.1, bundled npm 12.2.3 and Python 3.
The [workflow](../../workflows/promptfoo-poc.yml) pins the Node archive digest
and checks the npm lock's package integrity. It runs the evaluator inside a
network namespace with only loopback. On a local machine use an equivalent
loopback-only environment for the full run. The Python diagnostic serves
canned Chat Completions responses on a random loopback port with a dummy key.

From this directory, set OUTSIDE_CHECKOUT to a path in a persistent directory
you control. The final directory must be new.

~~~bash
npm ci --ignore-scripts --omit=optional --omit=dev --no-audit --no-fund
python3 -B qualify.py "$(command -v node)" "$PWD/node_modules/.bin/promptfoo" \
  "$OUTSIDE_CHECKOUT/promptfoo-qualification"
~~~

Add --no-loopback if your sandbox blocks local sockets. This runs the
artifact, standalone completeness and HTML controls and omits the mock
judge faults. The Python file is test infrastructure for this PoC only.

To reproduce the native paired view alone, use this directory and a clean Node
environment with telemetry and update checks disabled. Exit 100 is expected
because the fixture includes behavioral failures.

~~~bash
PROMPTFOO_DISABLE_TELEMETRY=1 PROMPTFOO_DISABLE_UPDATE=1 \
  ./node_modules/.bin/promptfoo eval --safe-mode --no-cache --no-write \
  -c comparison.yaml -o "$OUTSIDE_CHECKOUT/comparison.html"
~~~

## Read the native report

Download **synthetic-promptfoo-comparison** from the PoC workflow and open
comparison.html locally. The top shows six cells, four passes, two failures and
zero errors. Compare the Baseline example and Skill example columns on the
three case rows. **Win** moves from fail to pass, **Regression** moves from
pass to fail, and **Unchanged** passes in both. Counting cells gives 2/3 in
each arm and a 0-point difference on these saved examples. The top-line
66.7% pools the columns. Use **Details** on the failing regression cell to
read the submitted text and the failed equality assertion's reason. The report
shows the cell evidence directly. Repeated-trial uncertainty and activation
interpretation require separate evidence. Open incomplete-pair.html for the
short-circuit control. One arm reports an error with no completed assertions
and the other passes. The report retains those two statuses. The pair is
inconclusive.

An improvement review would start with the failed requirement and original
answer, then compare those with the skill's relevant instructions. Here the
outputs are authored examples, so the findings support no skill change.
Treat incomplete cells as inconclusive before comparing rates. Keep live or
private reports in a reviewed private location.

## Author a case

Add an ID, one task, a minimal public fixture, an observable result, and
declarative assertions. Use [comparison.yaml](comparison.yaml) for a paired
saved-output example. [Podman case 9](../../../.apm/skills/podman/evals/evals.json)
uses a five-requirement [rubric](podman-rubric.yaml). Its
[message template](rubric-prompt.json) places only the answer in the user
message. Keep control names and expected verdicts outside judge input.
For a structured artifact, take the bytes from the file and evaluate
against the contract in [summary-assertions.yaml](summary-assertions.yaml).
The PoC exercises one saved-file route separately. Review positive,
equivalent, malformed and missing controls before interpreting results.
