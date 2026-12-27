"""Validate untrusted SQL before it reaches DuckDB.

The query is parsed, every node is checked against an allowlist, and new SQL is generated from the checked
tree. The caller runs the generated SQL, never the input text, so comments and unusual spellings are gone.
"""

from __future__ import annotations

import string
import unicodedata

import sqlglot
from sqlglot import exp
from sqlglot.errors import ErrorLevel, ParseError, SqlglotError
from sqlglot.tokenizer_core import TokenType

from .schema import COLUMN_NAMES, TABLE_NAMES

DEFAULT_ROW_LIMIT = 200
MAX_SQL_LENGTH = 5000
MAX_NODES = 1500
MAX_DEPTH = 60
MAX_TABLE_REFERENCES = 12
# sqlglot's parse time doubles with each nested call that is spelled like a type, such as int(int(...)).
MAX_BRACKET_DEPTH = 10
# DuckDB does not count one huge string against its memory limit, and each concatenation can double a string.
MAX_CONCATENATIONS = 8

_DIALECT = "duckdb"

_STRUCTURE: frozenset[type[exp.Expr]] = frozenset(
    {
        exp.Select,
        exp.Union,
        exp.Intersect,
        exp.Except,
        exp.Subquery,
        exp.With,
        exp.CTE,
        exp.From,
        exp.Join,
        exp.Table,
        exp.TableAlias,
        exp.Where,
        exp.Group,
        exp.Having,
        exp.Qualify,
        exp.Order,
        exp.Ordered,
        exp.Limit,
        exp.Offset,
        exp.Distinct,
        exp.Window,
        exp.WindowSpec,
        exp.WithinGroup,
        exp.Filter,
        exp.IgnoreNulls,
        exp.RespectNulls,
        exp.Alias,
        exp.Column,
        exp.Identifier,
        exp.Star,
        exp.Literal,
        exp.Boolean,
        exp.Null,
        exp.Paren,
        exp.Tuple,
        exp.Var,
        exp.DataType,
        exp.DataTypeParam,
    }
)

_OPERATORS: frozenset[type[exp.Expr]] = frozenset(
    {
        exp.Add,
        exp.Sub,
        exp.Mul,
        exp.Div,
        exp.IntDiv,
        exp.Mod,
        exp.Neg,
        exp.And,
        exp.Or,
        exp.Not,
        exp.EQ,
        exp.NEQ,
        exp.GT,
        exp.GTE,
        exp.LT,
        exp.LTE,
        exp.NullSafeEQ,
        exp.NullSafeNEQ,
        exp.Is,
        exp.In,
        exp.Between,
        exp.Like,
        exp.ILike,
        exp.Escape,
        exp.DPipe,
        exp.Exists,
        exp.Any,
        exp.All,
    }
)

# Left out on purpose: functions whose output size or cost is set by an argument (repeat, lpad, range,
# format), replacements, which can multiply a string's length, and functions that build lists or read
# settings, files or the environment.
_FUNCTIONS: frozenset[type[exp.Expr]] = frozenset(
    {
        # Aggregates
        exp.Count,
        exp.CountIf,
        exp.Sum,
        exp.Avg,
        exp.Min,
        exp.Max,
        exp.Median,
        exp.Mode,
        exp.Stddev,
        exp.StddevSamp,
        exp.StddevPop,
        exp.Variance,
        exp.VariancePop,
        exp.PercentileCont,
        exp.PercentileDisc,
        exp.ApproxDistinct,
        exp.AnyValue,
        exp.First,
        exp.Last,
        exp.ArgMax,
        exp.ArgMin,
        exp.GroupConcat,
        exp.LogicalAnd,
        exp.LogicalOr,
        exp.Corr,
        # Window functions
        exp.RowNumber,
        exp.Rank,
        exp.DenseRank,
        exp.PercentRank,
        exp.CumeDist,
        exp.Ntile,
        exp.Lag,
        exp.Lead,
        exp.FirstValue,
        exp.LastValue,
        exp.NthValue,
        # Dates
        exp.CurrentDate,
        exp.Date,
        exp.DateAdd,
        exp.DateDiff,
        exp.DateFromParts,
        exp.DateTrunc,
        exp.TimestampTrunc,
        exp.Extract,
        exp.Interval,
        exp.LastDay,
        exp.Year,
        exp.Quarter,
        exp.Month,
        exp.Week,
        exp.WeekOfYear,
        exp.Day,
        exp.DayOfWeek,
        exp.DayOfWeekIso,
        exp.DayOfYear,
        exp.Dayname,
        exp.Monthname,
        exp.TimeToStr,
        exp.StrToTime,
        # Strings
        exp.Lower,
        exp.Upper,
        exp.Trim,
        exp.Length,
        exp.Substring,
        exp.Left,
        exp.Right,
        exp.Reverse,
        exp.Concat,
        exp.ConcatWs,
        exp.SplitPart,
        exp.StrPosition,
        exp.Contains,
        exp.StartsWith,
        exp.EndsWith,
        exp.RegexpLike,
        exp.RegexpFullMatch,
        exp.RegexpExtract,
        # Math
        exp.Abs,
        exp.Ceil,
        exp.Floor,
        exp.Round,
        exp.Trunc,
        exp.Sign,
        exp.Sqrt,
        exp.Pow,
        exp.Exp,
        exp.Ln,
        exp.Log,
        exp.Greatest,
        exp.Least,
        # Conditionals and casts
        exp.Case,
        exp.If,
        exp.Coalesce,
        exp.Nullif,
        exp.Cast,
        exp.TryCast,
    }
)

_ALLOWED_NODES = _STRUCTURE | _OPERATORS | _FUNCTIONS

_CAST_TYPES = frozenset(
    {
        exp.DType.BOOLEAN,
        exp.DType.TINYINT,
        exp.DType.SMALLINT,
        exp.DType.INT,
        exp.DType.BIGINT,
        exp.DType.FLOAT,
        exp.DType.DOUBLE,
        exp.DType.DECIMAL,
        exp.DType.TEXT,
        exp.DType.VARCHAR,
        exp.DType.DATE,
        exp.DType.TIMESTAMP,
        exp.DType.TIMESTAMPNTZ,
        exp.DType.INTERVAL,
    }
)

# sqlglot keeps date parts and ORDER BY ALL as raw words.
_WORDS = frozenset(
    {
        "ALL",
        "YEAR",
        "YEARS",
        "QUARTER",
        "QUARTERS",
        "MONTH",
        "MONTHS",
        "WEEK",
        "WEEKS",
        "DAY",
        "DAYS",
        "HOUR",
        "HOURS",
        "MINUTE",
        "MINUTES",
        "SECOND",
        "SECONDS",
        "DOW",
        "ISODOW",
        "DOY",
        "DAYOFWEEK",
        "DAYOFYEAR",
        "ISOYEAR",
        "EPOCH",
    }
)

# DuckDB reads these as values even when quoted, so an alias must not make them valid column names.
_RESERVED_NAMES = frozenset(
    {
        "current_catalog",
        "current_database",
        "current_role",
        "current_schema",
        "current_user",
        "session_user",
        "user",
    }
)

_ASCII_LOWER = str.maketrans(string.ascii_uppercase, string.ascii_lowercase)


class SqlRejected(ValueError):
    """The query is not allowed. The message is safe to show to the user."""


def validate(sql: str, *, max_rows: int = DEFAULT_ROW_LIMIT) -> str:
    """Return normalized SQL that yields at most `max_rows` rows, or raise `SqlRejected`."""
    if max_rows < 1:
        raise ValueError("max_rows must be positive")
    _check_text(sql)
    query = _parse(sql)
    _check(query)
    requested = _outer_limit(query)
    rows = max_rows if requested is None else min(requested, max_rows)
    # Limiting the outermost query, rather than wrapping it, keeps its ORDER BY effective.
    query.set("limit", exp.Limit(expression=exp.Literal.number(rows)))
    normalized = _generate(query)
    # Check what will actually run, in case generation changed the meaning of the checked tree.
    generated = _parse(normalized)
    _check(generated)
    if _outer_limit(generated) != rows:
        raise SqlRejected("The query is ambiguous; put subqueries in parentheses")
    return normalized


def _check_text(sql: str) -> None:
    if len(sql) > MAX_SQL_LENGTH:
        raise SqlRejected(f"The query is longer than {MAX_SQL_LENGTH} characters")
    for char in sql:
        # Control, invisible and surrogate characters can hide text from a reader or end a string early.
        if char not in "\t\n\r" and unicodedata.category(char) in {"Cc", "Cf", "Cs"}:
            raise SqlRejected("The query contains control or invisible characters")


def _check_brackets(sql: str) -> None:
    depth = 0
    for token in sqlglot.tokenize(sql, read=_DIALECT):
        if token.token_type in (TokenType.L_PAREN, TokenType.L_BRACKET, TokenType.L_BRACE):
            depth += 1
            if depth > MAX_BRACKET_DEPTH:
                raise SqlRejected("The query is nested too deeply")
        elif token.token_type in (TokenType.R_PAREN, TokenType.R_BRACKET, TokenType.R_BRACE):
            depth -= 1


def _parse(sql: str) -> exp.Query:
    try:
        _check_brackets(sql)
        statements = [statement for statement in sqlglot.parse(sql, read=_DIALECT) if statement is not None]
    except RecursionError:
        raise SqlRejected("The query is nested too deeply") from None
    except ParseError as error:
        raise SqlRejected(_describe_parse_error(error)) from None
    except (SqlglotError, IndexError):
        # Some statements, such as SHOW ALL, crash the parser instead of failing cleanly.
        raise SqlRejected("The query could not be parsed") from None
    if len(statements) != 1:
        raise SqlRejected("Exactly one SQL statement is required")
    statement = statements[0]
    while isinstance(statement, exp.Subquery) and _set_args(statement) == {"this"}:
        statement = statement.this
    if not isinstance(statement, (exp.Select, exp.Union, exp.Intersect, exp.Except)):
        raise SqlRejected("Only SELECT statements are allowed")
    return statement


def _describe_parse_error(error: ParseError) -> str:
    if not error.errors:
        return "The query could not be parsed"
    detail = error.errors[0]
    # Newer sqlglot versions report their recursion limit as a parse error.
    if "recursion depth" in str(detail.get("description")):
        return "The query is nested too deeply"
    return f"Syntax error near line {detail.get('line')}, column {detail.get('col')}"


def _set_args(node: exp.Expr) -> set[str]:
    return {name for name, value in node.args.items() if value}


def _fold(name: str) -> str:
    """Lowercase ASCII only, as DuckDB does. `str.lower` would also equate names DuckDB keeps apart."""
    return name.translate(_ASCII_LOWER)


def _check(query: exp.Query) -> None:
    _check_size(query)
    _Checker(query).visit(query, frozenset())


def _check_size(query: exp.Query) -> None:
    nodes = tables = concatenations = 0
    stack: list[tuple[exp.Expr, int]] = [(query, 1)]
    while stack:
        node, depth = stack.pop()
        nodes += 1
        tables += isinstance(node, exp.Table)
        if isinstance(node, exp.DPipe):
            concatenations += 1
        elif isinstance(node, (exp.Concat, exp.ConcatWs)):
            concatenations += len(node.expressions)
        if concatenations > MAX_CONCATENATIONS:
            raise SqlRejected(f"The query has more than {MAX_CONCATENATIONS} string concatenations")
        if depth > MAX_DEPTH:
            raise SqlRejected("The query is nested too deeply")
        if nodes > MAX_NODES:
            raise SqlRejected("The query is too complex")
        if tables > MAX_TABLE_REFERENCES:
            raise SqlRejected(f"The query has more than {MAX_TABLE_REFERENCES} table references")
        stack.extend((child, depth + 1) for child in node.iter_expressions())


class _Checker:
    """Walk the tree, tracking which CTE names are visible at each point."""

    def __init__(self, query: exp.Query) -> None:
        aliases = {_fold(node.alias) for node in query.find_all(exp.Alias)}
        renamed = {_fold(column.name) for node in query.find_all(exp.TableAlias) for column in node.columns}
        self._columns = (COLUMN_NAMES | aliases | renamed) - _RESERVED_NAMES

    def visit(self, node: exp.Expr, ctes: frozenset[str]) -> None:
        if type(node) not in _ALLOWED_NODES:
            raise SqlRejected(_describe_forbidden(node))
        if isinstance(node, exp.Table):
            self._check_table(node, ctes)
        elif isinstance(node, (exp.From, exp.Join)) and isinstance(node.this, exp.Query):
            # sqlglot accepts FROM SELECT ..., where the outer and inner clauses cannot be told apart.
            if not isinstance(node.this, exp.Subquery):
                raise SqlRejected("A subquery in FROM needs parentheses")
        elif isinstance(node, exp.Column):
            self._check_column(node)
        elif isinstance(node, exp.DataType):
            self._check_type(node)
        elif isinstance(node, exp.Var) and node.name.upper() not in _WORDS:
            raise SqlRejected(f"Unknown date part or keyword {node.name[:40]!r}")

        children = list(node.iter_expressions())
        for child in children:
            if isinstance(child, exp.With):
                ctes = self._visit_with(child, ctes)
        for child in children:
            if not isinstance(child, exp.With):
                self.visit(child, ctes)

    def _visit_with(self, node: exp.With, ctes: frozenset[str]) -> frozenset[str]:
        """Check each CTE and return the names visible to the query that owns the WITH clause."""
        if node.args.get("recursive"):
            raise SqlRejected("Recursive CTEs are not allowed")
        for cte in node.expressions:
            # A body sees earlier CTEs only. Its own name still refers to a real table at this point.
            self.visit(cte, ctes)
            ctes |= {_fold(cte.alias)}
        return ctes

    def _check_table(self, node: exp.Table, ctes: frozenset[str]) -> None:
        if not isinstance(node.this, exp.Identifier):
            raise SqlRejected("Table functions are not allowed")
        if node.args.get("db") or node.args.get("catalog"):
            raise SqlRejected("Schema-qualified table names are not allowed")
        if _set_args(node) - {"this", "alias", "joins"}:
            raise SqlRejected("Table modifiers such as sampling and pivoting are not allowed")
        if _fold(node.name) not in ctes | TABLE_NAMES:
            raise SqlRejected(f"Table {node.name[:80]!r} is not allowed")

    def _check_column(self, node: exp.Column) -> None:
        if node.args.get("db") or node.args.get("catalog"):
            raise SqlRejected("Schema-qualified column names are not allowed")
        if not isinstance(node.this, exp.Star) and _fold(node.name) not in self._columns:
            raise SqlRejected(f"Unknown column {node.name[:80]!r}")

    def _check_type(self, node: exp.DataType) -> None:
        if node.this not in _CAST_TYPES or node.args.get("nested"):
            raise SqlRejected("Casting to this type is not allowed")


def _describe_forbidden(node: exp.Expr) -> str:
    if isinstance(node, exp.Anonymous):
        return f"Function {node.name[:80]!r} is not allowed"
    if isinstance(node, exp.Func):
        return f"Function {node.sql_name()!r} is not allowed"
    return f"{type(node).__name__} is not allowed in a query"


def _outer_limit(query: exp.Query) -> int | None:
    limit = query.args.get("limit")
    if limit is None:
        return None
    value = limit.expression
    if not isinstance(value, exp.Literal) or value.is_string or not value.name.isdecimal():
        raise SqlRejected("The outer LIMIT must be a whole number")
    # Python refuses to convert very long digit strings. The caller caps the limit anyway.
    return int(value.name[:18]) if len(value.name) > 18 else int(value.name)


def _generate(query: exp.Query) -> str:
    try:
        # Quoting keeps identifiers from being read as keywords. `_RESERVED_NAMES` covers the exceptions.
        return query.sql(dialect=_DIALECT, identify=True, comments=False, unsupported_level=ErrorLevel.RAISE)
    except (SqlglotError, RecursionError):
        raise SqlRejected("The query uses syntax that is not supported") from None
