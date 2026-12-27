import { formatCount, formatDuration, formatValue } from "../lib/format";
import type { SqlResult } from "../types/api";
import { Notice } from "./Notice";

export function SqlView({ result, streaming }: { result: SqlResult | null; streaming: boolean }) {
  if (!result) {
    return <p className="empty">{streaming ? "No SQL query yet." : "No SQL query was run for this question."}</p>;
  }
  const { sql, columns, rows, row_count, truncated, elapsed_ms, error } = result;
  const alignment = columns.map((_, index) =>
    rows.some((row) => typeof row[index] === "number") ? "numeric" : undefined,
  );

  return (
    <div id="sql-result" className="sql" tabIndex={-1}>
      <h3>Query</h3>
      <pre className="sql__code" tabIndex={0} aria-label="SQL query">
        <code>{sql || "No query text was returned."}</code>
      </pre>
      {error !== null ? (
        <Notice tone="error" title="The query failed">
          {error}
        </Notice>
      ) : (
        <>
          <h3>Result</h3>
          <p className="sql__summary">
            {formatCount(row_count)} {row_count === 1 ? "row" : "rows"} in {formatDuration(elapsed_ms)}
          </p>
          {truncated && (
            <Notice tone="info" title="Result truncated">
              The query matched more rows than the limit allows. Only the first {formatCount(rows.length)} are shown.
            </Notice>
          )}
          {rows.length === 0 ? (
            <p className="empty">The query returned no rows.</p>
          ) : (
            <div className="table-scroll" tabIndex={0} role="group" aria-label="Query result">
              <table>
                <thead>
                  <tr>
                    {columns.map((column, index) => (
                      <th key={index} scope="col" className={alignment[index]}>
                        {column}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, rowIndex) => (
                    <tr key={rowIndex}>
                      {row.map((cell, index) => (
                        <td key={index} className={alignment[index]}>
                          {formatValue(cell)}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </div>
  );
}
