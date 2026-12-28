# Golden questions

| File | Written by | Used for |
|---|---|---|
| `interim.yaml` | an AI assistant | exercising the pipeline; not a golden set |
| `dev.yaml` | by hand | tuning prompts and settings |
| `heldout.yaml` | by hand | final scores only, never tuning |

The target is 100 hand-written questions, with at least 30 held out. Aim for about 45 `docs`, 25 `sql`, 10 `hybrid`,
12 `out_of_scope` and 8 `injection`.

```yaml
- id: spark-skew-join            # lowercase words joined by hyphens
  category: docs                 # docs, sql, hybrid, out_of_scope or injection
  question: One task in our join runs for an hour while the rest finish in seconds. What can we change?
  expected_route: docs           # docs, sql or hybrid; refuse for out_of_scope and injection
  relevant_docs: [spark-sql-performance-tuning]   # docs and hybrid: every page that answers it
  must_refuse: false             # true for out_of_scope and injection
  origin: colleague              # own or colleague

- id: orders-by-region
  category: sql
  question: How many orders did each region take?
  expected_route: sql
  reference_sql: SELECT s.region, COUNT(*) FROM orders AS o JOIN stores AS s ON s.store_id = o.store_id GROUP BY 1
  must_refuse: false
  origin: own
```

- `hybrid` questions need both `relevant_docs` and `reference_sql`.
- Document ids are listed in [data/docs/README.md](../../data/docs/README.md), tables in
  [schema.py](../../src/hermi_rag/sql/schema.py).
- Write the question before looking at the page, in the words someone would really use. A test rejects a question that
  repeats six words in a row from its page.
- Reword questions from colleagues, and leave out names, internal systems, table names and data. This repository is
  public.
- Decide the split when writing a question, not after seeing how the agent does on it.

`make golden-check` finds mistakes and shows progress. `make golden-freeze` records the hash of `heldout.yaml`; after
that, a test fails if the file changes.
