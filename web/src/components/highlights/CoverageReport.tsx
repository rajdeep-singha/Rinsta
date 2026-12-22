import type { Count, Coverage } from "../../types";

function Tally({ label, count }: { label: string; count: Count }) {
  return (
    <span className={count.found < count.card ? "tally short" : "tally"}>
      {label} {count.found}/{count.card}
    </span>
  );
}

/** How much of the scorecard the scan found, innings by innings. */
export default function CoverageReport({ coverage }: { coverage: Coverage[] }) {
  return (
    <div className="coverage">
      {coverage.map((row) => (
        <div key={row.innings} className="coverage-row">
          <strong>{row.team}</strong>
          <Tally label="Wickets" count={row.wickets} />
          <Tally label="Sixes" count={row.sixes} />
          <Tally label="Fours" count={row.fours} />
          <em>{row.missing.length ? `Not found: ${row.missing.join("; ")}` : "Everything on the card found"}</em>
        </div>
      ))}
    </div>
  );
}
