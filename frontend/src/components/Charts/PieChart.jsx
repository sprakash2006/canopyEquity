import { PRIORITIES } from "../ui/ui";

// Ward counts per priority class as a segmented bar.
export default function LandCoverChart({ dashboard = [] }) {
    const counts = Object.fromEntries(PRIORITIES.map((p) => [p.key, 0]));
    dashboard.forEach((ward) => {
        const key = String(ward.Priority || ward.priority || "LOW").toUpperCase();
        if (counts[key] !== undefined) counts[key] += 1;
    });

    const total = dashboard.length;
    if (!total) return <div className="empty">No wards.</div>;

    const dominant = PRIORITIES.reduce((a, b) => (counts[b.key] > counts[a.key] ? b : a), PRIORITIES[0]);

    return (
        <>
            <div className="segbar" role="img" aria-label="Wards by priority">
                {PRIORITIES.filter((p) => counts[p.key] > 0).map((p) => (
                    <span
                        key={p.key}
                        style={{ flexGrow: counts[p.key], background: p.color }}
                        title={`${p.label}: ${counts[p.key]}`}
                    />
                ))}
            </div>
            <div className="legend-list">
                {PRIORITIES.map((p) => (
                    <div className="legend-row" key={p.key}>
                        <span className="legend-swatch" style={{ background: p.color }} />
                        <span>{p.label}</span>
                        <span className="num">{counts[p.key]}</span>
                        <span className="pct">{Math.round((counts[p.key] / total) * 100)}%</span>
                    </div>
                ))}
            </div>
            <p className="finding">
                {total} wards · largest class: <strong>{dominant.label}</strong> ({Math.round((counts[dominant.key] / total) * 100)}%)
            </p>
        </>
    );
}
