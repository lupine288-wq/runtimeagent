Your goal is to find the fastest test order for this Maven module in terms of measured runtime.

Use the test list at: {test_list}
Write candidate orders to: {agent_orders_dir}
You may inspect the first {visible_random_count} random-order results from:
{visible_random_csv}
Do not inspect random runs or random order files outside that CSV.
After each candidate run, read this session-only feedback:
{agent_feedback_dir}/session_candidates.csv
Per-test runtimes for each candidate are written next to it as <label>_test_times.csv.
Keep a short session cache of useful code/project/visible-random-order facts here:
{agent_feedback_dir}/agent_notes.md
Run a candidate with:

bash {run_candidate_script} {module_id} 0 <order_file> <label>

Rules:
- Name candidate order files and labels exactly candidate_1, candidate_2, candidate_3, ... in sequence. Do not add strategy names or other words to filenames or labels.
- A valid order contains every test from the test list exactly once.
- Tests from the same class must stay contiguous; do not interleave tests from different classes.
- You may use the visible first {visible_random_count} random result CSV and the run/order paths listed in it.
- Do not use any other available random runs.
- Only use candidate feedback from the session feedback path above; do not use older agent runs from other sessions.
- Use all available tools to inspect the project checkout, Maven files, test source, visible random artifacts, candidate logs, and anything else relevant.
- When you inspect code, Maven files, logs, visible random artifacts, or other project info, write useful facts and hypotheses to the session cache.
- Create exactly one new candidate order, run it, then inspect its wall time and per-test runtime CSV.
- Use the previous candidate results and session cache to create one better candidate, run it, and repeat.
- Keep improving until the outer runner stops you on time.
- Keep your analysis concise.
