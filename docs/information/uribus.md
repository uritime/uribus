# UriBus record streams, query and TUI

`uritime-uribus` owns the reusable, read-only record layer over the existing
URI Bus runtime. The governed process bus stays in `uritime-urtlog`; the
package re-exports it and adds append-only JSONL streams, one SQL-subset
parser, and a terminal UI.

## Compatibility and migration

- Reader: `uribus.records` accepts both `uritime.uribus.record/v1` and the
  existing `uritime.urtlog.record/v2` envelope. Producers do not need to
  change to be readable.
- Writer: `uribus.records.write_jsonl` emits v1 by default and preserves every
  input field. `to_uribus_record` performs the same promotion for one record.
- Existing `uritime.urtlog.record/v2` producers (cotutorial, Willman, coding
  agent, ...) keep working. Adoption is explicit: switch a producer only after
  its reader and tests accept v1.
- Rollback: stop using the v1 writer and keep the v2 writer. The reader still
  accepts both schemas, so no stored stream is rewritten.
- The runtime never rewrites a stream during a query or TUI session.

## Public surfaces

| Surface | Purpose |
| --- | --- |
| `uribus.time` | `now_us`, `format_us`, `time_path` and `parse_time_us` |
| `uribus.uri` | `parse_uri_parts` and `clean_segment` |
| `uribus.record_builder.build_record` | Canonical 5-mode builder with v1/v2 schema and an application redaction hook |
| `uribus.cli_common` | Shared query/TUI argparse options, default paths and stdin reader |
| `uribus.records.iter_jsonl` / `read_records` | Read v1/v2 JSONL with derived `at_us`, `ticket` and `repo` fields |
| `uribus.records.write_jsonl` | Append or replace a JSONL stream, v1 by default |
| `uribus.records.record_index` | Run and causation indexes by event id |
| `uribus.records.filter_records` | Time, source, kind, status, stage, run, ticket, repo and free-text filters |
| `uribus.query.parse_query` / `run_query` | One SQL-subset parser and sqlite3 executor |
| `uribus.query.format_rows` | Stable `table`, `json`, `jsonl` and `csv` output |
| `uribus.tui.TuiState` | Headless filter/sort/group/plan/detail/export model |
| `uribus.tui.run_tui` | Curses live-tail adapter |
| `uribus` CLI | `query` and `tui`, plus `python -m uribus` |

## Query grammar

```
select <fields|*|aggregates>
from records
[where <expr>]
[group by <fields>]
[order by <field [asc|desc]>]
[limit <number>]
```

Comparisons: `= != > >= < <=`. Sets and text: `[not] in`, `[not] like`,
`is [not] null`. Boolean: `and/or/not`, parentheses. Time sugar:
`now() - interval 24 hour`, `since`, `until`. Aggregates: `count`, `min`,
`max`, `sum`, `avg`.

Fields include `event_id`, `kind`, `source`, `status`, `stage`, `run_id`,
`parent_run_id`, `ticket`, `repo`, `uri`, `summary`, `actor`, `schema`,
`log_type`, `causation_id`, `urt_at`/`at`/`time`/`timestamp`, `text`, and
dotted paths such as `metadata.step_id`. Time aliases compare as UTC
microseconds; `select *` returns the normalized record.

The sqlite3 backend is enforced. `duckdb` and `clickhouse` are accepted as
reserved seam values and fail closed in this build.

## TUI

`TuiState` is plain Python, so live-tail reload, filtering, sorting, grouping,
the plan view, detail and export are tested headlessly. `run_tui` only does
terminal I/O.

Controls: `j/k` move, `/` filter, `s` cycle sort, `o` sort prompt, `g`/`G`
top/bottom, `R` group by run, `p` plan view (`template -> intent -> log`),
`Enter` detail, `e` export, `r` reload, `q` quit.

## CLI

```bash
uribus query "select kind, count(*) as n from records group by kind" --path runs --jsonl
uribus query "select event_id from records where status = 'failed' order by urt_at desc" --path run.uribus.jsonl
uribus tui --path runs --group-by-run
```

`URIBUS_RECORD_PATH` supplies default paths; `--stdin` reads JSONL from
standard input. The CLI exits `2` for an invalid query, engine or path.

## Protected publication

Canary revision 2: the explicit profile is loaded by the deployed coordinator.

The explicit `uritime/uribus` OneDev profile is deployed. It installs the pinned
URTLog runtime from the local PR mirror, installs this package without network
dependencies, and then runs the package tests. The account inventory remains
the discovery source; the explicit profile supplies the dependency installation
that the generic owner-group profile lacks.

This canary keeps the pull request open for the exact-head
`onedev/local-verify` observation before the independent Validator decides
publication.
