// FAKE backend for looking at the interface without the real API. Every value it returns is made up
// and labelled FAKE. Never use its output as a result.
//
//   node dev/stub-server.mjs
//
// Words in the question pick a scenario: "weather" is refused, "fail" ends in an error.
import { createServer } from "node:http";
import { setTimeout as sleep } from "node:timers/promises";

const PORT = 8000;

const chunks = [1, 2, 3].map((rank) => ({
  chunk: {
    id: `fake#${rank}`,
    doc_id: "fake",
    title: `FAKE document ${rank}`,
    section: "Made-up section",
    text: `FAKE passage ${rank}. This text exists only to check the layout of the evidence panel.\n<b>Markup must show as text.</b>`,
    position: rank,
    tags: ["fake", "layout"],
    source_path: `fake/document-${rank}.md`,
  },
  rank,
  score: 1 / rank,
  scores: { bm25: 9 - rank * 2, dense: 0.4 + rank / 10, rrf: 0.034 - rank / 1000, ...(rank < 3 && { rerank: 2 - rank * 1.5 }) },
}));

const sql = {
  sql: "SELECT fake_region, fake_total\nFROM fake_sales\nORDER BY fake_total DESC\nLIMIT 3",
  columns: ["fake_region", "fake_total"],
  rows: [["FAKE north", 111], ["FAKE south", 22], ["FAKE west", null]],
  row_count: 3,
  truncated: true,
  elapsed_ms: 1.5,
  error: null,
};

const trace = [
  { name: "router", status: "ok", duration_ms: 1.1, attributes: { note: "FAKE", route: "hybrid" } },
  { name: "synthesizer", status: "ok", duration_ms: 222, attributes: { note: "FAKE" } },
  { name: "guardrail", status: "retry", duration_ms: 3.3, attributes: { reason: "FAKE missing citation" } },
  { name: "synthesizer", status: "ok", duration_ms: 211, attributes: { note: "FAKE", citations: ["D1", "S1"] } },
];

const base = {
  refused: false,
  refusal_reason: null,
  trace_id: "FAKE-trace",
  retries: 1,
  usage: { input_tokens: 1111, output_tokens: 22, estimated: true },
  latency_ms: 1111,
  llm_provider: "mock",
  llm_model: "FAKE stub",
  is_mock: true,
};

const answer = {
  ...base,
  text: "FAKE answer from the stub server. This sentence stands in for a claim about a document [D1], and this one for a second passage [D2].\n\nThis paragraph stands in for a number read from the SQL result [S1]. <b>Markup must show as text.</b>",
  route: "hybrid",
  citations: [
    ...chunks.slice(0, 2).map(({ chunk, score }, index) => ({
      marker: `D${index + 1}`, kind: "document", title: chunk.title, snippet: `FAKE snippet ${index + 1}, quoted from the passage.`,
      chunk_id: chunk.id, doc_id: chunk.doc_id, section: chunk.section, score,
    })),
    { marker: "S1", kind: "sql", title: "FAKE query result", snippet: "fake_region = FAKE north, fake_total = 111", chunk_id: null, doc_id: null, section: null, score: null },
  ],
  chunks,
  sql,
  trace,
};

const refusal = {
  ...base,
  text: "FAKE refusal. This question is outside the documents and the retail data.",
  route: "refuse",
  refused: true,
  refusal_reason: "FAKE out of scope",
  citations: [],
  chunks: [],
  sql: null,
  trace: trace.slice(0, 1),
};

const fakeScore = (value) => ({ recall_at_5: value, mrr_at_5: value, n: 1 });
const report = {
  generated_at: "FAKE, not a real report",
  llm: { provider: "mock", model: "FAKE stub", is_mock: true },
  splits: { dev: { questions: 1 }, heldout: { questions: 1 } },
  retrieval: { bm25: { dev: fakeScore(0.111), heldout: fakeScore(0.111) } },
  end_to_end: { dev: { fake_metric: { value: 0.111, n: 1 } }, heldout: { fake_metric: { value: null } } },
  not_measured: [{ metric: "dense", reason: "FAKE reason" }, { metric: "fake_metric", reason: "FAKE reason" }],
};

function sendJson(response, body) {
  response.writeHead(200, { "Content-Type": "application/json" });
  response.end(JSON.stringify(body));
}

async function streamAnswer(request, response) {
  let body = "";
  for await (const part of request) body += part;
  const { question } = JSON.parse(body);
  const send = (event, data) => response.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
  const final = /weather/i.test(question) ? refusal : answer;

  response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-cache" });
  await sleep(400);
  send("route", { route: final.route, reason: "FAKE" });
  if (!final.refused) {
    await sleep(400);
    send("retrieval", { chunks });
    send("sql", sql);
  }
  for (const step of final.trace) send("trace", step);
  for (const word of final.text.split(/(?<= )/)) {
    if (response.destroyed) return;
    await sleep(40);
    send("token", { text: word });
    if (/fail/i.test(question) && word.startsWith("stands")) {
      send("error", { message: "FAKE failure from the stub server." });
      send("done", {});
      response.end();
      return;
    }
  }
  send("final", final);
  send("done", {});
  response.end();
}

createServer((request, response) => {
  const route = `${request.method} ${request.url}`;
  if (route === "GET /api/health") sendJson(response, { status: "ok", llm_provider: "mock", is_mock: true, components: {} });
  else if (route === "GET /api/evals") sendJson(response, report);
  else if (route === "POST /api/chat/stream") {
    streamAnswer(request, response).catch(() => response.destroy());
  } else response.writeHead(404).end();
}).listen(PORT, "127.0.0.1", () => console.log(`FAKE stub API on http://localhost:${PORT}`));
