"""Shared SQL-subset query surface for append-only URI Bus record streams.

The grammar is deliberately small and stable::

    SELECT <fields|*|aggregates>
    FROM <source>
    WHERE <expr>
    GROUP BY <fields>
    ORDER BY <field [ASC|DESC]>
    LIMIT <number>

``WHERE`` supports ``= != > >= < <=``, ``[NOT] IN (...)``, ``[NOT] LIKE``,
``AND``/``OR``/``NOT``, and the time sugar ``now() - interval N unit`` plus
``since``/``until``. The executor loads JSONL records into an in-memory
SQLite table, so callers get one parser and one stable result shape regardless
of the requested output format.
"""

from __future__ import annotations

import csv
import io
import json
import re
import sqlite3
from contextlib import closing
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any, Iterable, Iterator, Mapping, Sequence

from .records import (
    expand_record_paths,
    normalize_record,
    iter_jsonl,
    record_repo,
    record_ticket,
    record_time_us,
)
from .time import INTERVAL_UNITS, TimeValueError, format_us, now_us, parse_time_us

SUPPORTED_QUERY_ENGINES = ("sqlite", "duckdb", "clickhouse")
SUPPORTED_OUTPUT_FORMATS = ("table", "json", "jsonl", "csv")

_TIME_FIELDS = frozenset({"urt_at", "at", "time", "timestamp", "urt.at"})
_COLUMN_FIELDS = {
    "event_id": "event_id",
    "kind": "kind",
    "source": "source",
    "status": "status",
    "stage": "stage",
    "run_id": "run_id",
    "parent_run_id": "parent_run_id",
    "ticket": "ticket",
    "repo": "repo",
    "uri": "uri",
    "summary": "summary",
    "actor": "actor",
    "schema": "schema",
    "log_type": "log_type",
    "causation_id": "causation_id",
    "text": "search_text",
}
_AGGREGATES = frozenset({"count", "min", "max", "sum", "avg"})
_FIELD_PATH_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*(\.[A-Za-z_][A-Za-z0-9_]*)*$")
_ESCAPE_RE = re.compile(
    r"\\(?:[0-7]{1,3}|x[0-9A-Fa-f]{0,2}|u[0-9A-Fa-f]{0,4}|U[0-9A-Fa-f]{0,8}|N\{[^}]*\}|[abfnrtv\\'\"])"
)
_TOKEN_RE = re.compile(
    r"""\s*(?:
        (?P<string>'(?:[^'\\]|\\.|'')*'|"(?:[^"\\]|\\.)*")
      | (?P<number>\d+(?:\.\d+)?)
      | (?P<ident>[A-Za-z_][A-Za-z0-9_.]*)
      | (?P<op><=|>=|!=|<>|=|<|>|\+|-)
      | (?P<punct>[(),*;])
    )""",
    re.VERBOSE,
)


class QueryError(ValueError):
    """The query text or one of its operands is outside the supported subset."""


@dataclass(frozen=True)
class Token:
    kind: str
    value: str
    position: int


@dataclass(frozen=True)
class Operand:
    kind: str
    value: Any = None


@dataclass(frozen=True)
class SelectItem:
    expression: str
    alias: str
    aggregate: str | None = None
    argument: str | None = None
    star: bool = False


@dataclass(frozen=True)
class QueryPlan:
    raw: str
    select: tuple[SelectItem, ...]
    source: str | None = None
    where: tuple[Any, ...] | None = None
    group_by: tuple[str, ...] = ()
    order_by: tuple[tuple[str, bool], ...] = ()
    limit: int | None = None


@dataclass
class QueryResult:
    rows: list[dict[str, Any]]
    plan: QueryPlan
    engine: str = "sqlite"
    record_count: int = 0


def _tokenize(sql: str) -> list[Token]:
    tokens: list[Token] = []
    position = 0
    while position < len(sql):
        match = _TOKEN_RE.match(sql, position)
        if not match:
            if sql[position:].strip() in ("", ";"):
                break
            raise QueryError(f"Unexpected character at position {position}: {sql[position:position + 20]!r}")
        kind = match.lastgroup or ""
        tokens.append(Token(kind, match.group(kind), position))
        position = match.end()
    return [token for token in tokens if token.value != ";"] if tokens and tokens[-1].value == ";" else tokens


def _decode_string(raw: str) -> str:
    quote = raw[0]
    body = raw[1:-1]
    if quote == "'":
        body = body.replace("''", "'")
    try:
        # Decode escapes one by one: unicode_escape reads raw UTF-8 text as Latin-1.
        return _ESCAPE_RE.sub(lambda match: match.group().encode("ascii").decode("unicode_escape"), body)
    except UnicodeError as exc:
        raise QueryError(f"Invalid string literal: {raw!r}") from exc


def _interval_seconds(amount: Token, unit: Token) -> int:
    if amount.kind != "number" or unit.kind != "ident":
        raise QueryError("INTERVAL expects a number and a unit")
    unit_us = INTERVAL_UNITS.get(unit.value.lower())
    if unit_us is None:
        raise QueryError(f"Unsupported interval unit: {unit.value.lower()}")
    return int(float(amount.value) * unit_us) // 1_000_000


class _Parser:
    def __init__(self, tokens: Sequence[Token]) -> None:
        self.tokens = list(tokens)
        self.index = 0

    def peek(self, offset: int = 0) -> Token | None:
        index = self.index + offset
        return self.tokens[index] if index < len(self.tokens) else None

    def at(self, kind: str, value: str | None = None) -> bool:
        token = self.peek()
        if token is None or token.kind != kind:
            return False
        return value is None or token.value.lower() == value.lower()

    def at_keyword(self, *words: str) -> bool:
        token = self.peek()
        return token is not None and token.kind == "ident" and token.value.lower() in {w.lower() for w in words}

    def take(self) -> Token:
        token = self.peek()
        if token is None:
            raise QueryError("Unexpected end of query")
        self.index += 1
        return token

    def expect_keyword(self, word: str) -> Token:
        if not self.at_keyword(word):
            token = self.peek()
            found = token.value if token else "end of query"
            raise QueryError(f"Expected {word.upper()}, found {found!r}")
        return self.take()

    def expect_punct(self, punct: str) -> Token:
        token = self.peek()
        if token is None or token.kind != "punct" or token.value != punct:
            found = token.value if token else "end of query"
            raise QueryError(f"Expected {punct!r}, found {found!r}")
        return self.take()

    def parse(self) -> QueryPlan:
        self.expect_keyword("select")
        select = self.parse_select_list()
        source = None
        if self.at_keyword("from"):
            self.take()
            source = self.take().value
        where = None
        if self.at_keyword("where"):
            self.take()
            where = self.parse_where()
        while self.at_keyword("since", "until"):
            expression = self.parse_predicate()
            where = expression if where is None else ("and", where, expression)
        group_by: tuple[str, ...] = ()
        if self.at_keyword("group"):
            self.take()
            self.expect_keyword("by")
            group_by = self.parse_field_list()
        order_by: tuple[tuple[str, bool], ...] = ()
        if self.at_keyword("order"):
            self.take()
            self.expect_keyword("by")
            order_by = self.parse_order_list()
        limit = None
        if self.at_keyword("limit"):
            self.take()
            token = self.take()
            if token.kind != "number" or "." in token.value:
                raise QueryError("LIMIT expects a non-negative integer")
            limit = int(token.value)
        if self.peek() is not None:
            raise QueryError(f"Unexpected token after query: {self.peek().value!r}")
        return QueryPlan(
            raw="",
            select=tuple(select),
            source=source,
            where=where,
            group_by=group_by,
            order_by=order_by,
            limit=limit,
        )

    def parse_select_list(self) -> list[SelectItem]:
        items: list[SelectItem] = []
        while True:
            items.append(self.parse_select_item())
            if not self.at("punct", ","):
                break
            self.take()
        if not items:
            raise QueryError("SELECT requires at least one expression")
        return items

    def parse_select_item(self) -> SelectItem:
        if self.at("punct", "*"):
            self.take()
            return SelectItem(expression="*", alias="*", star=True)
        token = self.peek()
        if token is None:
            raise QueryError("Unexpected end of SELECT list")
        if token.kind != "ident":
            raise QueryError(f"Unsupported SELECT expression: {token.value!r}")
        name = self.take().value
        aggregate = None
        argument = None
        if self.at("punct", "("):
            self.take()
            aggregate = name.lower()
            if aggregate not in _AGGREGATES:
                raise QueryError(f"Unsupported aggregate function: {name}")
            if self.at("punct", "*"):
                argument = "*"
                self.take()
            else:
                argument = self.take().value
            self.expect_punct(")")
        alias = name if aggregate is None else f"{aggregate}({argument})"
        if self.at_keyword("as"):
            self.take()
            alias_token = self.take()
            if alias_token.kind not in {"ident", "string"}:
                raise QueryError("Alias must be an identifier or string")
            alias = alias_token.value if alias_token.kind == "ident" else _decode_string(alias_token.value)
        return SelectItem(expression=name, alias=alias, aggregate=aggregate, argument=argument)

    def parse_field_list(self) -> tuple[str, ...]:
        fields: list[str] = []
        while True:
            token = self.take()
            if token.kind != "ident":
                raise QueryError(f"Expected a field name, found {token.value!r}")
            fields.append(token.value)
            if not self.at("punct", ","):
                break
            self.take()
        return tuple(fields)

    def parse_order_list(self) -> tuple[tuple[str, bool], ...]:
        order: list[tuple[str, bool]] = []
        while True:
            token = self.take()
            if token.kind != "ident":
                raise QueryError(f"Expected an order field, found {token.value!r}")
            descending = False
            if self.at_keyword("asc", "desc"):
                descending = self.take().value.lower() == "desc"
            order.append((token.value, descending))
            if not self.at("punct", ","):
                break
            self.take()
        return tuple(order)

    def parse_where(self) -> tuple[Any, ...]:
        expression = self.parse_or()
        while self.at_keyword("since", "until"):
            expression = ("and", expression, self.parse_predicate())
        return expression

    def parse_or(self) -> tuple[Any, ...]:
        left = self.parse_and()
        while self.at_keyword("or"):
            self.take()
            left = ("or", left, self.parse_and())
        return left

    def parse_and(self) -> tuple[Any, ...]:
        left = self.parse_not()
        while True:
            if self.at_keyword("and"):
                self.take()
                left = ("and", left, self.parse_not())
            elif self.at_keyword("since", "until"):
                left = ("and", left, self.parse_predicate())
            else:
                break
        return left

    def parse_not(self) -> tuple[Any, ...]:
        if self.at_keyword("not"):
            self.take()
            return ("not", self.parse_not())
        if self.at("punct", "("):
            self.take()
            inner = self.parse_or()
            self.expect_punct(")")
            return inner
        return self.parse_predicate()

    def parse_predicate(self) -> tuple[Any, ...]:
        if self.at_keyword("since", "until"):
            keyword = self.take().value.lower()
            return (keyword, self.parse_operand())
        left = self.parse_operand()
        token = self.peek()
        if token is not None and token.kind == "op" and token.value in {"=", "!=", "<>", "<", "<=", ">", ">="}:
            operator = self.take().value
            if operator == "<>":
                operator = "!="
            return ("cmp", left, operator, self.parse_operand())
        if self.at_keyword("is"):
            self.take()
            negated = False
            if self.at_keyword("not"):
                negated = True
                self.take()
            self.expect_keyword("null")
            return ("is_null", left, negated)
        negated = False
        if self.at_keyword("not"):
            negated = True
            self.take()
        if self.at_keyword("in"):
            self.take()
            self.expect_punct("(")
            values: list[Operand] = []
            while not self.at("punct", ")"):
                values.append(self.parse_operand())
                if self.at("punct", ","):
                    self.take()
                    continue
                break
            self.expect_punct(")")
            return ("in", left, tuple(values), negated)
        if self.at_keyword("like"):
            self.take()
            return ("like", left, self.parse_operand(), negated)
        if negated:
            raise QueryError("NOT must be followed by IN or LIKE inside a predicate")
        raise QueryError(f"Expected a comparison after {left.value!r}")

    def parse_operand(self) -> Operand:
        token = self.peek()
        if token is None:
            raise QueryError("Unexpected end of expression")
        if token.kind == "string":
            self.take()
            return Operand("literal", _decode_string(token.value))
        if token.kind == "number":
            self.take()
            value: Any = float(token.value) if "." in token.value else int(token.value)
            return Operand("literal", value)
        if token.kind == "ident":
            lowered = token.value.lower()
            if lowered in {"true", "false"}:
                self.take()
                return Operand("literal", lowered == "true")
            if lowered == "null":
                self.take()
                return Operand("literal", None)
            if lowered == "now":
                self.take()
                if self.at("punct", "("):
                    self.take()
                    self.expect_punct(")")
                return self.parse_time_math(0)
            if lowered == "interval":
                self.take()
                return self.parse_interval()
            self.take()
            if self.at("punct", "("):
                # A function call other than now() is not part of the subset.
                raise QueryError(f"Unsupported function call: {token.value}")
            return Operand("field", token.value)
        if token.kind == "op" and token.value == "-":
            self.take()
            operand = self.parse_operand()
            if operand.kind == "literal" and isinstance(operand.value, (int, float)):
                return Operand("literal", -operand.value)
            raise QueryError("Unary minus is only supported on numeric literals")
        raise QueryError(f"Unsupported operand: {token.value!r}")

    def parse_time_math(self, base_seconds_ago: int) -> Operand:
        seconds_ago = base_seconds_ago
        while self.at("op", "-") or self.at("op", "+"):
            sign = 1 if self.take().value == "-" else -1
            if not self.at_keyword("interval"):
                raise QueryError("now() arithmetic only supports INTERVAL")
            self.take()
            seconds_ago += sign * _interval_seconds(self.take(), self.take())
        return Operand("time_ago", seconds_ago)

    def parse_interval(self) -> Operand:
        return Operand("time_ago", _interval_seconds(self.take(), self.take()))


def parse_query(sql: str) -> QueryPlan:
    """Parse one SQL-subset query into an immutable plan."""
    text = (sql or "").strip()
    if not text:
        raise QueryError("Query is empty")
    parser = _Parser(_tokenize(text))
    plan = parser.parse()
    return replace(plan, raw=text)


def _field_sql(name: str) -> str:
    lowered = name.lower()
    if lowered in _TIME_FIELDS:
        return "at_us"
    if lowered in _COLUMN_FIELDS:
        return _COLUMN_FIELDS[lowered]
    if not _FIELD_PATH_RE.match(name):
        raise QueryError(f"Unsupported field expression: {name!r}")
    return f"json_extract(record, '$.{name}')"


def _is_time_field(name: str) -> bool:
    return name.lower() in _TIME_FIELDS


def _time_value(operand: Operand, now: int) -> int:
    if operand.kind == "time_ago":
        return now - int(operand.value) * 1_000_000
    if operand.kind == "literal":
        try:
            return parse_time_us(operand.value, now=now)
        except TimeValueError as exc:
            raise QueryError(str(exc)) from exc
    raise QueryError("A time comparison requires a literal or now() expression")


def _render_operand(operand: Operand, *, field_is_time: bool, params: list[Any], now: int) -> str:
    if operand.kind == "field":
        return _field_sql(str(operand.value))
    if operand.kind == "time_ago":
        params.append(_time_value(operand, now))
        return "?"
    if operand.kind == "literal":
        value = operand.value
        if field_is_time and value is not None:
            value = _time_value(operand, now)
        params.append(value)
        return "?"
    raise QueryError(f"Unsupported operand kind: {operand.kind}")


def _render_expr(expression: tuple[Any, ...], params: list[Any], now: int) -> str:
    kind = expression[0]
    if kind == "and":
        return f"({_render_expr(expression[1], params, now)} AND {_render_expr(expression[2], params, now)})"
    if kind == "or":
        return f"({_render_expr(expression[1], params, now)} OR {_render_expr(expression[2], params, now)})"
    if kind == "not":
        return f"NOT ({_render_expr(expression[1], params, now)})"
    if kind in {"since", "until"}:
        operand: Operand = expression[1]
        params.append(_time_value(operand, now))
        operator = ">=" if kind == "since" else "<="
        return f"at_us {operator} ?"
    if kind == "is_null":
        left: Operand = expression[1]
        negated: bool = expression[2]
        if left.kind != "field":
            raise QueryError("IS NULL requires a field")
        return f"{_field_sql(str(left.value))} IS {'NOT ' if negated else ''}NULL"
    if kind == "cmp":
        left: Operand = expression[1]
        operator: str = expression[2]
        right: Operand = expression[3]
        if left.kind != "field":
            raise QueryError("The left side of a comparison must be a field")
        left_sql = _field_sql(str(left.value))
        if right.kind == "literal" and right.value is None:
            return f"{left_sql} IS {'NOT ' if operator == '!=' else ''}NULL"
        right_sql = _render_operand(right, field_is_time=_is_time_field(str(left.value)), params=params, now=now)
        return f"{left_sql} {operator} {right_sql}"
    if kind == "in":
        left: Operand = expression[1]
        values: tuple[Operand, ...] = expression[2]
        negated: bool = expression[3]
        if left.kind != "field":
            raise QueryError("The left side of IN must be a field")
        left_sql = _field_sql(str(left.value))
        placeholders = []
        for operand in values:
            if operand.kind == "field":
                placeholders.append(_field_sql(str(operand.value)))
            else:
                placeholders.append(_render_operand(operand, field_is_time=_is_time_field(str(left.value)), params=params, now=now))
        keyword = "NOT IN" if negated else "IN"
        return f"{left_sql} {keyword} ({', '.join(placeholders)})"
    if kind == "like":
        left: Operand = expression[1]
        right: Operand = expression[2]
        negated: bool = expression[3]
        if left.kind != "field":
            raise QueryError("The left side of LIKE must be a field")
        left_sql = _field_sql(str(left.value))
        if right.kind != "literal" or not isinstance(right.value, str):
            raise QueryError("LIKE requires a string pattern")
        # search_text is stored in lower case; SQLite LIKE folds only ASCII letters.
        params.append(right.value.lower() if left_sql == "search_text" else right.value)
        return f"{left_sql} {'NOT LIKE' if negated else 'LIKE'} ?"
    if kind == "contains_text":
        params.append(str(expression[1]).lower())
        return "instr(search_text, ?) > 0"
    raise QueryError(f"Unsupported expression: {kind}")


def _filter_expressions(
    *,
    run_id: str | None = None,
    kind: str | Sequence[str] | None = None,
    status: str | Sequence[str] | None = None,
    stage: str | None = None,
    source: str | None = None,
    ticket: str | None = None,
    repo: str | None = None,
    since: Any = None,
    until: Any = None,
    text: str | None = None,
) -> list[tuple[Any, ...]]:
    expressions: list[tuple[Any, ...]] = []

    def add_in(field: str, values: str | Sequence[str] | None) -> None:
        if values is None:
            return
        items = [values] if isinstance(values, str) else list(values)
        if not items:
            return
        expressions.append(("in", Operand("field", field), tuple(Operand("literal", item) for item in items), False))

    add_in("kind", kind)
    add_in("status", status)
    if run_id:
        expressions.append(("cmp", Operand("field", "run_id"), "=", Operand("literal", run_id)))
    if stage:
        expressions.append(("cmp", Operand("field", "stage"), "=", Operand("literal", stage)))
    if source:
        expressions.append(("cmp", Operand("field", "source"), "=", Operand("literal", source)))
    if ticket:
        expressions.append(("cmp", Operand("field", "ticket"), "=", Operand("literal", ticket)))
    if repo:
        expressions.append(("cmp", Operand("field", "repo"), "=", Operand("literal", repo)))
    if since not in (None, ""):
        expressions.append(("since", Operand("literal", since)))
    if until not in (None, ""):
        expressions.append(("until", Operand("literal", until)))
    if text:
        expressions.append(("contains_text", text))
    return expressions


@dataclass(frozen=True)
class _JsonlRecords:
    """Only iter_jsonl may supply already normalized, strictly checked rows."""

    paths: list[Path]

    def __iter__(self) -> Iterator[dict[str, Any]]:
        for path in self.paths:
            yield from iter_jsonl(path)


def _column_value(value: Any) -> Any:
    """Keep a heterogeneous value queryable when SQLite has no matching type."""
    if isinstance(value, (Mapping, list, tuple)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, int) and not -(2**63) <= value < 2**63:
        return str(value)
    return value


def _quote_identifier(name: str) -> str:
    return '"' + name.replace('"', '""') + '"'


def _build_table(connection: sqlite3.Connection, records: Iterable[Mapping[str, Any]]) -> int:
    connection.row_factory = sqlite3.Row
    connection.execute(
        """
        CREATE TABLE records (
            seq INTEGER PRIMARY KEY,
            event_id TEXT,
            kind TEXT,
            source TEXT,
            status TEXT,
            stage TEXT,
            run_id TEXT,
            parent_run_id TEXT,
            ticket TEXT,
            repo TEXT,
            uri TEXT,
            summary TEXT,
            actor TEXT,
            schema TEXT,
            log_type TEXT,
            causation_id TEXT,
            at_us INTEGER,
            search_text TEXT,
            record TEXT NOT NULL
        )
        """
    )
    count = 0
    normalized = records if isinstance(records, _JsonlRecords) else (
        normalize_record(raw, strict=False) for raw in records
    )
    for index, record in enumerate(normalized):
        uri = record.get("uri")
        if not isinstance(uri, str):
            uri = record.get("uri_raw")
        payload = json.dumps(record, ensure_ascii=False, separators=(",", ":"))
        connection.execute(
            """
            INSERT INTO records (
                seq, event_id, kind, source, status, stage, run_id, parent_run_id,
                ticket, repo, uri, summary, actor, schema, log_type, causation_id,
                at_us, search_text, record
            ) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)
            """,
            tuple(_column_value(value) for value in (
                index,
                record.get("event_id"),
                record.get("kind"),
                record.get("source"),
                record.get("status"),
                record.get("stage"),
                record.get("run_id"),
                record.get("parent_run_id"),
                record_ticket(record),
                record_repo(record),
                uri,
                record.get("summary"),
                record.get("actor"),
                record.get("schema"),
                record.get("log_type"),
                record.get("causation_id"),
                record_time_us(record),
                payload.lower(),
                payload,
            )),
        )
        count += 1
    connection.commit()
    return count


def _apply_overrides(
    plan: QueryPlan,
    *,
    sort: str | None,
    limit: int | None,
    filters: Sequence[tuple[Any, ...]],
) -> QueryPlan:
    if limit is not None and int(limit) < 0:
        raise QueryError("LIMIT cannot be negative")
    order_by = plan.order_by
    if sort and not order_by:
        field_name = sort.strip()
        descending = field_name.startswith("-")
        if descending or field_name.startswith("+"):
            field_name = field_name[1:]
        if not field_name:
            raise QueryError("Sort field is empty")
        order_by = ((field_name, descending),)
    expressions = list(filters)
    if plan.where is not None:
        expressions.append(plan.where)
    where: tuple[Any, ...] | None = None
    for expression in expressions:
        where = expression if where is None else ("and", where, expression)
    return replace(
        plan,
        where=where,
        order_by=order_by,
        limit=plan.limit if limit is None else int(limit),
    )


def _compile_select(effective: QueryPlan, effective_now: int) -> tuple[str, list[Any], list[SelectItem]]:
    """Compile the restricted grammar before opening any records."""
    params: list[Any] = []
    if any(item.star for item in effective.select) and effective.group_by:
        raise QueryError("SELECT * cannot be combined with GROUP BY")
    selected: list[SelectItem] = list(effective.select)
    if effective.group_by and not any(item.aggregate for item in selected):
        selected.append(SelectItem(expression="COUNT(*)", alias="count", aggregate="count", argument="*"))
    select_parts: list[str] = []
    for item in selected:
        if item.star:
            select_parts.append("record")
        elif item.aggregate:
            argument = item.argument or "*"
            if item.aggregate == "count" and argument == "*":
                expression_sql = "COUNT(*)"
            else:
                expression_sql = f"{item.aggregate.upper()}({_field_sql(argument)})"
            select_parts.append(f"{expression_sql} AS {_quote_identifier(item.alias)}")
        else:
            select_parts.append(f"{_field_sql(item.expression)} AS {_quote_identifier(item.alias)}")
    sql_parts = [f"SELECT {', '.join(select_parts)} FROM records"]
    if effective.where is not None:
        sql_parts.append(f"WHERE {_render_expr(effective.where, params, effective_now)}")
    if effective.group_by:
        sql_parts.append("GROUP BY " + ", ".join(_field_sql(name) for name in effective.group_by))
    if effective.order_by:
        order_parts: list[str] = []
        aliases = {item.alias: item for item in selected}
        for name, descending in effective.order_by:
            if name in aliases:
                expression_sql = _quote_identifier(name)
            else:
                expression_sql = _field_sql(name)
            order_parts.append(f"{expression_sql} {'DESC' if descending else 'ASC'}")
        sql_parts.append("ORDER BY " + ", ".join(order_parts))
    if effective.limit is not None:
        sql_parts.append("LIMIT ?")
        params.append(effective.limit)
    statement = " ".join(sql_parts)
    return statement, params, selected


def run_query(
    records: Iterable[Mapping[str, Any]],
    sql: str | None = None,
    *,
    plan: QueryPlan | None = None,
    engine: str = "sqlite",
    sort: str | None = None,
    limit: int | None = None,
    run_id: str | None = None,
    kind: str | Sequence[str] | None = None,
    status: str | Sequence[str] | None = None,
    stage: str | None = None,
    source: str | None = None,
    ticket: str | None = None,
    repo: str | None = None,
    since: Any = None,
    until: Any = None,
    text: str | None = None,
    now: int | None = None,
) -> QueryResult:
    """Execute one query over normalized records and return stable row dictionaries."""
    engine_name = (engine or "sqlite").strip().lower()
    if engine_name not in SUPPORTED_QUERY_ENGINES:
        raise QueryError(f"Unsupported query engine {engine!r}")
    if engine_name != "sqlite":
        raise QueryError(
            f"Query engine {engine_name!r} is not available in this build; use --engine sqlite"
        )
    if plan is None:
        plan = parse_query(sql or "select *")
    filters = _filter_expressions(
        run_id=run_id,
        kind=kind,
        status=status,
        stage=stage,
        source=source,
        ticket=ticket,
        repo=repo,
        since=since,
        until=until,
        text=text,
    )
    effective = _apply_overrides(plan, sort=sort, limit=limit, filters=filters)
    effective_now = now_us() if now is None else int(now)
    statement, params, selected = _compile_select(effective, effective_now)
    with closing(sqlite3.connect(":memory:")) as connection:
        record_count = _build_table(connection, records)
        rows: list[dict[str, Any]] = []
        has_star = any(item.star for item in selected)
        time_aliases = {
            item.alias
            for item in selected
            if not item.aggregate and not item.star and _is_time_field(item.expression)
        }
        time_aliases.update(
            item.alias for item in selected if item.aggregate in {"min", "max"} and item.argument and _is_time_field(item.argument)
        )
        try:
            for row in connection.execute(statement, params):
                if has_star:
                    payload = json.loads(row["record"])
                    rows.append(normalize_record(payload, strict=False))
                    continue
                item_map = {item.alias: row[index] for index, item in enumerate(selected)}
                for alias in time_aliases:
                    if item_map.get(alias) is not None:
                        item_map[alias] = format_us(item_map[alias])
                rows.append(item_map)
        except (sqlite3.Error, OverflowError) as exc:
            raise QueryError(f"Query cannot be executed: {exc}") from exc
        return QueryResult(rows=rows, plan=effective, engine=engine_name, record_count=record_count)


def query_paths(paths: Iterable[str | Path], sql: str | None = None, **options: Any) -> QueryResult:
    """Read JSONL paths and execute a query against them."""
    selected = expand_record_paths(paths)
    return run_query(_JsonlRecords(selected), sql, **options)


def _columns(rows: Sequence[Mapping[str, Any]]) -> list[str]:
    columns: list[str] = []
    seen: set[str] = set()
    for row in rows:
        for key in row:
            if key not in seen:
                seen.add(key)
                columns.append(key)
    return columns


def _cell(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        return json.dumps(value, ensure_ascii=False, separators=(",", ":"))
    return str(value)


def format_table(rows: Sequence[Mapping[str, Any]], *, max_width: int = 40) -> str:
    columns = _columns(rows)
    if not columns:
        return "(0 rows)"
    rendered = [[_cell(row.get(column)) for column in columns] for row in rows]
    widths = [len(column) for column in columns]
    for values in rendered:
        for index, value in enumerate(values):
            widths[index] = min(max(widths[index], len(value)), max_width)

    def clamp(value: str, width: int) -> str:
        if len(value) > width:
            return value[: max(0, width - 1)] + "…"
        return value.ljust(width)

    lines = ["  ".join(clamp(column, widths[i]) for i, column in enumerate(columns))]
    lines.append("  ".join("-" * widths[i] for i in range(len(columns))))
    for values in rendered:
        lines.append("  ".join(clamp(value, widths[i]) for i, value in enumerate(values)))
    lines.append(f"({len(rows)} rows)")
    return "\n".join(lines)


def format_csv(rows: Sequence[Mapping[str, Any]]) -> str:
    columns = _columns(rows)
    buffer = io.StringIO()
    writer = csv.DictWriter(buffer, fieldnames=columns, extrasaction="ignore")
    if columns:
        writer.writeheader()
        for row in rows:
            writer.writerow({key: _cell(row.get(key)) for key in columns})
    return buffer.getvalue().rstrip("\n")


def format_rows(rows: Sequence[Mapping[str, Any]], fmt: str = "table") -> str:
    selected = (fmt or "table").strip().lower()
    if selected not in SUPPORTED_OUTPUT_FORMATS:
        raise QueryError(f"Unsupported output format {fmt!r}")
    if selected == "json":
        return json.dumps(list(rows), indent=2, ensure_ascii=False)
    if selected == "jsonl":
        return "\n".join(json.dumps(row, ensure_ascii=False, separators=(",", ":")) for row in rows)
    if selected == "csv":
        return format_csv(rows)
    return format_table(rows)
