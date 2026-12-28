const EXAMPLES = [
  { kind: "Documents", question: "How do I clean up thousands of small files in an Iceberg table?" },
  { kind: "Documents", question: "When does Spark choose a broadcast join?" },
  { kind: "SQL data", question: "Which five products brought in the most revenue?" },
  { kind: "Both", question: "What was total revenue by month, and how would I partition an Iceberg table by month?" },
  { kind: "Out of scope", question: "What will the weather be in Lisbon tomorrow?" },
];

export function ExampleQuestions({ onPick }: { onPick: (question: string) => void }) {
  return (
    <section className="examples" aria-labelledby="examples-title">
      <h2 id="examples-title">Ask the docs, the data, or both</h2>
      <p>
        Answers cite <span className="ink-document">documents as D1, D2</span> and{" "}
        <span className="ink-sql">query results as S1</span>. Open a citation to check it.
      </p>
      <ul>
        {EXAMPLES.map(({ kind, question }) => (
          <li key={question}>
            <button type="button" onClick={() => onPick(question)}>
              <span>{question}</span>
              <small>{kind}</small>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
