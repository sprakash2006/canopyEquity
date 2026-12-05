// Priority ramp for impact scores: green (low) -> yellow -> red (high).
// Same stops as COLOR_STOPS in backend/impact_engine/web_export.py.
const STOPS = [
    [0, [26, 152, 80]],
    [0.25, [145, 207, 96]],
    [0.5, [242, 201, 76]],
    [0.75, [252, 141, 89]],
    [1, [215, 48, 39]],
];

export const ZERO_COLOR = "#A9B2C7";

export function rampRgb(t) {
    const x = Math.min(1, Math.max(0, Number.isFinite(t) ? t : 0));
    for (let i = 1; i < STOPS.length; i += 1) {
        const [p1, c1] = STOPS[i];
        const [p0, c0] = STOPS[i - 1];
        if (x <= p1) {
            const k = (x - p0) / (p1 - p0);
            return c0.map((v, j) => Math.round(v + (c1[j] - v) * k));
        }
    }
    return STOPS[STOPS.length - 1][1];
}

export function rampColor(value, max = 100) {
    if (!Number.isFinite(value) || value <= 0) return ZERO_COLOR;
    const [r, g, b] = rampRgb(value / (max || 1));
    return `rgb(${r}, ${g}, ${b})`;
}

export function RampLegend({ max = 100, label }) {
    const steps = 8;
    return (
        <div>
            {label && <span className="eyebrow">{label}</span>}
            <div className="legend-scale-bar">
                <span style={{ background: ZERO_COLOR, flex: "0 0 14px" }} title="0 (not plantable)" />
                {Array.from({ length: steps }, (_, i) => (
                    <span key={i} style={{ background: rampColor(((i + 0.5) / steps) * max, max) }} />
                ))}
            </div>
            <div className="legend-ticks"><span>0</span><span>{(max / 2).toFixed(max >= 20 ? 0 : 1)}</span><span>{max.toFixed(max >= 20 ? 0 : 1)}</span></div>
        </div>
    );
}
