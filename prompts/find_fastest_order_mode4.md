Your goal is to find the fastest test order in terms of runtime for this Maven module at version 0.

You are given historical timing context from previous versions of the same module:

- Historical context CSV: `{historical_context_csv}`
- Historical context versions: `{historical_context_versions}`
- Version 0 test list: `{test_list}`

The historical orders were adapted to version 0 in the `adapted_v0_order_file` column. Use the historical timings and adapted orders as evidence, but any order you create must contain exactly the version 0 tests from `{test_list}`.

You may inspect code, pom files, Maven metadata, test names, historical order files, adapted order files, or any other relevant project files. You may also use:

- Order adapter: `{order_adapter}`
- Test-list extractor: `{extract_test_list}`

Create up to `{max_agent_orders}` candidate orders, ranked from best to worst:

```text
{agent_orders_dir}/candidate_1.txt
{agent_orders_dir}/candidate_2.txt
...
```

Rules:

- Each candidate file must contain one test per line.
- Each candidate must include every version 0 test exactly once.
- Tests from different classes must not be interleaved.
- Put your strongest candidate in `candidate_1.txt`.
- Use only the candidate filenames above.

Runtime feedback for candidate executions in this session will appear here:

```text
{agent_feedback_dir}
```

Focus on creating the best ranked set of candidate orders within the available time.
