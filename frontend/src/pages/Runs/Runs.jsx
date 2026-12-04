import { useEffect, useState } from "react";

import { getRuns } from "../../services/api";
import { PageHead, Card, Note, Empty, Badge, Loading } from "../../components/ui/ui";

export default function Runs() {
    const [runs, setRuns] = useState(null);
    const [error, setError] = useState("");

    useEffect(() => {
        getRuns()
            .then((r) => setRuns(r.data.runs || []))
            .catch(() => setError("Run history is unavailable."));
    }, []);

    return (
        <div className="page">
            <PageHead title="Run history" meta={runs ? `${runs.length} archived runs` : undefined} />
            {error && <Note tone="crimson" icon="alert">{error}</Note>}
            {!error && runs === null && <Loading label="Loading runs" />}
            {runs && runs.length === 0 && <Card><Empty>No archived runs.</Empty></Card>}
            {runs && runs.length > 0 && (
                <Card flush title="Archived runs" sub="Absolute need uses fixed temperature, canopy and vegetation ranges, so it can be compared between runs; the Priority score cannot.">
                    <div className="table-wrap">
                        <table className="tbl">
                            <thead>
                                <tr><th>Started</th><th>Status</th><th>Input</th><th className="num" title="Fixed-range need score, comparable between runs">Absolute need</th><th className="num">Files</th><th>Input SHA-256</th></tr>
                            </thead>
                            <tbody>
                                {runs.map((run) => (
                                    <tr key={run.run_id}>
                                        <td>{run.created_at ? new Date(run.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "--"}</td>
                                        <td><Badge tone={run.status === "completed" ? "navy" : "crimson"}>{run.status === "completed" ? "Completed" : run.status || "Unknown"}</Badge></td>
                                        <td className="cell-ellipsis" title={run.input?.filename}>{run.input?.filename || "--"}</td>
                                        <td className="num">{run.absolute_need_mean == null ? "--" : Number(run.absolute_need_mean).toFixed(1)}</td>
                                        <td className="num">{run.files?.length ?? 0}</td>
                                        <td className="mono faint" title={run.input?.sha256}>{run.input?.sha256 ? `${run.input.sha256.slice(0, 12)}…` : "--"}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                </Card>
            )}
        </div>
    );
}
