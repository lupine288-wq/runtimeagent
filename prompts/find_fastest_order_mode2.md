Your goal is to find the fastest test order for the Maven module in terms of measured runtime.

Use the test list at: {test_list}
Write candidate orders to: {agent_orders_dir}
You may inspect the first {visible_random_count} random-order results from:
{visible_random_csv}
Do not inspect random runs or random order files outside that CSV.
After each candidate run, read this session-only feedback:
{agent_feedback_dir}/session_candidates.csv
Per-test runtimes for each candidate are written next to it as <label>_test_times.csv.
Keep a short session cache of code/project/visible-random-order facts here:
{agent_feedback_dir}/agent_notes.md
The launcher will run your candidate files after you exit, from best to worst.
Name the files exactly candidate_1.txt, candidate_2.txt, ..., candidate_{max_agent_orders}.txt, ranked best to worst by number.
If you choose to run one manually, use:

bash {run_candidate_script} {module_id} 0 <order_file> <label>

Rules:
- Use labels exactly candidate_1, candidate_2, ..., candidate_{max_agent_orders}. Do not add strategy names or other words to filenames or labels.
- A valid order contains every test from the test list exactly once.
- Tests from the same class must stay contiguous; do not interleave tests from different classes.
- You may use the visible first {visible_random_count} random result CSV and the run/order paths listed in it.
- Do not use any other available random runs.
- Only use candidate feedback from the session feedback path above; do not use older agent runs from other sessions.
- Use all available tools to inspect the project checkout, Maven files, test source, visible random artifacts, candidate logs, and anything else relevant.
- When you inspect code, Maven files, logs, visible random artifacts, or other project info, write useful facts and hypotheses to the session cache.
- Create {max_agent_orders} valid candidate order files as a batch, ranked best to worst by candidate number.
- Prefer exiting after writing the {max_agent_orders} ranked files; the launcher will run them best-to-worst until the held-out time budget from random runs {heldout_start}-{heldout_end} is met.
- If you run any candidate manually, review its wall time, per-test runtime CSV, and session cache before deciding the remaining ranked files.
- Stop after you have generated {max_agent_orders} candidate order file(s).
- Keep your analysis concise; the outer runner may stop you on time or generated-order count.
