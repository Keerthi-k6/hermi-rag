import { formatScore, humanize } from "../lib/format";
import type { RetrievedChunk } from "../types/api";

const STAGES = ["bm25", "dense", "rrf", "rerank"];
const STAGE_LABELS: Record<string, string> = { bm25: "BM25", dense: "Dense", rrf: "Fused (RRF)", rerank: "Rerank" };

/** Position of a score within its column, from 0 (lowest) to 1 (highest). */
function relativeStrength(score: number, column: number[]): number {
  const low = Math.min(...column);
  const high = Math.max(...column);
  return high === low ? 1 : (score - low) / (high - low);
}

export function PassageList({ chunks, streaming }: { chunks: RetrievedChunk[]; streaming: boolean }) {
  if (chunks.length === 0) {
    return <p className="empty">{streaming ? "No passages yet." : "No document passages were retrieved."}</p>;
  }

  const present = new Set(chunks.flatMap(({ scores }) => Object.keys(scores)));
  const stages = [
    ...STAGES.filter((stage) => present.has(stage)),
    ...[...present].filter((stage) => !STAGES.includes(stage)),
  ];
  const columns = new Map(
    stages.map((stage) => [stage, chunks.flatMap(({ scores }) => scores[stage] ?? [])] as const),
  );

  return (
    <>
      {stages.length > 0 && (
        <div className="table-scroll" tabIndex={0} role="group" aria-label="Scores by retrieval stage">
          <table className="scores">
            <caption>
              Score from each retrieval stage. Shading compares passages within one column; stages use different
              scales.
            </caption>
            <thead>
              <tr>
                <th scope="col">Rank</th>
                {stages.map((stage) => (
                  <th key={stage} scope="col">
                    {STAGE_LABELS[stage] ?? humanize(stage)}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {chunks.map(({ chunk, rank, scores }) => (
                <tr key={chunk.id}>
                  <th scope="row">
                    {rank} <span className="visually-hidden">{chunk.title}</span>
                  </th>
                  {stages.map((stage) => {
                    const score = scores[stage];
                    if (score === undefined) return <td key={stage}>none</td>;
                    const strength = relativeStrength(score, columns.get(stage) ?? []);
                    return (
                      <td key={stage} style={{ "--strength": `${Math.round(strength * 45)}%` }}>
                        {formatScore(score)}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <ol className="passages">
        {chunks.map(({ chunk, rank, score }) => (
          <li key={chunk.id} id={`passage-${chunk.id}`} tabIndex={-1}>
            <span className="passages__rank" aria-label={`Rank ${rank}`}>
              {rank}
            </span>
            <h3>{chunk.title}</h3>
            {chunk.section && <p className="source__section">Section: {chunk.section}</p>}
            <p className="passages__text">{chunk.text}</p>
            <p className="source__footer">
              <span>Final score {formatScore(score)}</span>
              {chunk.tags.length > 0 && <span>Tags: {chunk.tags.join(", ")}</span>}
              {chunk.source_path && <span>{chunk.source_path}</span>}
            </p>
          </li>
        ))}
      </ol>
    </>
  );
}
