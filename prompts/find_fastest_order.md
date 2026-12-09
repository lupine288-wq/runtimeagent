Your goal is to find the fastest test order for this Maven module in terms of measured runtime.

Use the test list at: {test_list}
Write candidate orders to: {agent_orders_dir}
After each candidate run, read this session-only feedback:
{agent_feedback_dir}/session_candidates.csv
Per-test runtimes for each candidate are written next to it as <label>_test_times.csv.
Keep a short session cache of useful code/project facts here:
{agent_feedback_dir}/agent_notes.md
Run a candidate with:

bash {run_candidate_script} {module_id} 0 <order_file> <label>

Rules:
- Name candidate order files and labels exactly candidate_1, candidate_2, candidate_3, ... in sequence. Do not add strategy names or other words to filenames or labels.
- A valid order contains every test from the test list exactly once.
- Tests from the same class must stay contiguous; do not interleave tests from different classes.
- Do not inspect or use random-baseline runs, random-baseline timings, or the random-baseline order.
- Only use candidate feedback from the session feedback path above; do not use older agent runs from other sessions.
- Use all available tools to inspect the project checkout, Maven files, test source, logs, and anything else relevant.
- When you inspect code, Maven files, logs, or other project info, write the useful facts and hypotheses to the session cache. Read that cache before choosing each later order, and add more facts when you inspect more.
- Create exactly one new candidate order, run it, then inspect its wall time and per-test runtime CSV.
- Before creating each later candidate order, review the previous session candidate wall times, per-test runtime CSVs, and session cache, then use that evidence to choose a better strategy.
- Stop after you have generated {max_agent_orders} candidate order file(s).
- Keep your analysis concise; the outer runner may stop you on time or generated-order count.
- Keep improving until the process is stopped.
