import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import Icon from "../Icon/Icon";
import { Note, Badge } from "../ui/ui";
import { getPipelineStatus } from "../../services/api";

const STEPS = [
    { key: "upload", name: "Satellite upload" },
    { key: "ai_engine", name: "Segmentation" },
    { key: "impact_engine", name: "Impact analysis" },
    { key: "ward_engine", name: "Ward ranking" },
    { key: "recommendation_engine", name: "Recommendations" },
    { key: "export", name: "Export" },
];

const STATUS = {
    completed: { label: "Done", tone: "navy", cls: "is-done" },
    running: { label: "Running", tone: "gold", cls: "is-running" },
    failed: { label: "Failed", tone: "crimson", cls: "is-failed" },
};

export default function ProgressTracker({ lastRun = null }) {
    const [pipeline, setPipeline] = useState({});
    const [loading, setLoading] = useState(true);
    const [error, setError] = useState(false);

    useEffect(() => {
        const loadStatus = async () => {
            try {
                const response = await getPipelineStatus();
                setPipeline(response.data.pipeline || {});
                setError(false);
            } catch (err) {
                console.error("Pipeline Error:", err);
                setError(true);
            } finally {
                setLoading(false);
            }
        };
        loadStatus();
        const interval = setInterval(loadStatus, 5000);
        return () => clearInterval(interval);
    }, []);

    const warnings = Array.isArray(pipeline.warnings) ? pipeline.warnings : [];
    const idle = !loading && !error && STEPS.every((s) => (pipeline[s.key]?.status || "pending") === "pending");

    // Nothing running: show the last finished run instead of six "Waiting" rows.
    if (idle && lastRun) {
        const done = lastRun.completed_at || lastRun.created_at;
        const runWarnings = Array.isArray(lastRun.warnings) ? lastRun.warnings : [];
        return (
            <div className="steps-wrap">
                <div className="steps">
                    <div className="step"><span className="step-name">Status</span><Badge tone={lastRun.status === "completed" ? "navy" : "crimson"}>{lastRun.status === "completed" ? "Idle, last run done" : lastRun.status}</Badge></div>
                    <div className="step"><span className="step-name">Finished</span><span className="faint">{done ? new Date(done).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : "--"}</span></div>
                    <div className="step"><span className="step-name">Input image</span><span className="faint mono cell-ellipsis" title={lastRun.input?.filename}>{lastRun.input?.filename || "--"}</span></div>
                    <div className="step"><span className="step-name">Outputs</span><span className="faint">{(lastRun.files || []).length} files</span></div>
                </div>
                {runWarnings.length > 0 && (
                    <div style={{ marginTop: 12 }}>
                        <Note tone="gold" icon="alert">{runWarnings[0]}</Note>
                    </div>
                )}
                <div style={{ display: "flex", gap: 8, marginTop: 12, flexWrap: "wrap" }}>
                    <Link to="/upload" className="btn btn-primary btn-sm">New analysis</Link>
                    <Link to="/runs" className="btn btn-ghost btn-sm">Run history</Link>
                </div>
            </div>
        );
    }

    return (
        <div className="steps-wrap">
            {error && <Note tone="crimson" icon="alert">Backend unavailable.</Note>}

            {/* Data-quality warnings for this run (issue #14). */}
            {warnings.length > 0 && (
                <div style={{ marginBottom: 12 }}>
                    <Note tone="gold" icon="alert">
                        <strong>Data quality warnings</strong>
                        <ul>
                            {warnings.map((warning) => <li key={warning}>{warning}</li>)}
                        </ul>
                    </Note>
                </div>
            )}

            <div className="steps">
                {STEPS.map((step, i) => {
                    const status = pipeline[step.key]?.status || "pending";
                    const info = STATUS[status];
                    return (
                        <div key={step.key} className={`step ${info?.cls || ""}`}>
                            <span className="step-num">
                                {status === "completed" ? <Icon name="check" size={14} /> : String(i + 1).padStart(2, "0")}
                            </span>
                            <span className="step-name">{step.name}</span>
                            {loading ? (
                                <Icon name="spinner" size={14} />
                            ) : info ? (
                                <Badge tone={info.tone}>{info.label}</Badge>
                            ) : (
                                <Badge tone="mist">Waiting</Badge>
                            )}
                        </div>
                    );
                })}
            </div>
        </div>
    );
}
