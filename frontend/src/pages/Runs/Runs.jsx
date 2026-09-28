import { useEffect, useState } from "react";
import { History, CheckCircle2, XCircle, Clock } from "lucide-react";
import { getRuns } from "../../services/api";
import "./Runs.css";

export default function Runs() {
    const [runs, setRuns] = useState([]);
    const [error, setError] = useState("");
    useEffect(() => { getRuns().then((r) => setRuns(r.data.runs || [])).catch(() => setError("Run history is unavailable.")); }, []);
    return <section className="runs-page">
        <header><div><span>REPRODUCIBILITY</span><h1>Analysis run history</h1><p>Archived outputs, input checksums, and pipeline metadata.</p></div><History /></header>
        {error && <div className="runs-empty">{error}</div>}
        {!error && !runs.length && <div className="runs-empty"><Clock /> No archived runs yet. Complete an analysis to create one.</div>}
        <div className="runs-grid">{runs.map((run) => <article className="run-card" key={run.run_id}>
            <div className="run-card-top">{run.status === "completed" ? <CheckCircle2 /> : <XCircle />}<strong>{run.status || "unknown"}</strong></div>
            <h2>{run.run_id}</h2><p>{run.created_at ? new Date(run.created_at).toLocaleString() : "Timestamp unavailable"}</p>
            <dl><div><dt>Pipeline</dt><dd>{run.pipeline_version || "Not recorded"}</dd></div><div><dt>Archived files</dt><dd>{run.files?.length ?? 0}</dd></div></dl>
            <small>Input SHA-256: {run.input?.sha256 ? `${run.input.sha256.slice(0, 16)}…` : "Not recorded"}</small>
        </article>)}</div>
    </section>;
}
