import { useState } from "react";
import type { InventoryObservation } from "../lib/inventory";

export default function InventoryObservations({ reason, observations }: {
  reason: string;
  observations: InventoryObservation[];
}) {
  const [search, setSearch] = useState("");
  const [source, setSource] = useState("");
  const sources = [...new Set(observations.map((row) => row.source))].sort();
  const visible = observations.filter((row) =>
    (!source || row.source === source) && row.sku.toLowerCase().includes(search.trim().toLowerCase()));
  return (
    <section className="v2-card">
      <div className="v2-banner warn" role="status">{reason}</div>
      <h2>Source observations</h2>
      <p>Recorded quantities are historical source values. They do not establish current stock. Up to 100 recent records are shown.</p>
      {observations.length === 0 ? <p>No source observations are available.</p> : (
        <>
        <div className="v2-form-row">
          <label>Search recent SKUs <input value={search} onChange={(event) => setSearch(event.target.value)} /></label>
          <label>Source <select value={source} onChange={(event) => setSource(event.target.value)}>
            <option value="">All sources</option>
            {sources.map((item) => <option key={item} value={item}>{item}</option>)}
          </select></label>
        </div>
        {visible.length === 0 ? <p>No recent observations match these filters.</p> :
        <div className="v2-table-wrap">
          <table className="v2-table">
            <thead><tr><th>Observation date</th><th>Recorded at</th><th>SKU</th><th>Source</th><th>Store</th><th>Batch / lot</th><th>Reported quantity</th></tr></thead>
            <tbody>{visible.map((row) => (
              <tr key={`${row.source}:${row.id}`}>
                <td>{row.snapshot_date}</td><td>{row.recorded_at}</td><td>{row.sku}</td><td>{row.source}</td>
                <td>{row.store_id ?? "—"}</td><td>{[row.batch_number, row.lot_number].filter(Boolean).join(" / ") || "—"}</td>
                <td>{row.quantity_on_hand ?? "Unknown"}</td>
              </tr>
            ))}</tbody>
          </table>
        </div>
        }
        </>
      )}
    </section>
  );
}
