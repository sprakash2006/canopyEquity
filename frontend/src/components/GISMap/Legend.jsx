// Same ramp as COLOR_STOPS in backend/impact_engine/web_export.py,
// which colours the server-rendered impact PNG.
import { rampColor } from "../Charts/impactRamp";

const RAMP = Array.from({ length: 8 }, (_, i) => rampColor(((i + 0.5) / 8) * 100));

export const LAND_COVER = [
    ["#22396F", "Canopy"],
    ["#FCF1D0", "Bare / other"],
    ["#383A3F", "Built-up"],
    ["#9A7A26", "Cropland"],
];

const CONFIDENCE = [
    ["#22396F", "≥ 80%"],
    ["#9A7A26", "60–79%"],
    ["#7A2230", "< 60%"],
];

export default function Legend({ showLandCover = false, showConfidence = false }) {
    return (
        <aside className="legend" aria-label="Map legend">
            <h4>Plantation priority</h4>
            <div className="legend-scale-bar">
                {RAMP.map((c) => <span key={c} style={{ background: c }} />)}
            </div>
            <div className="legend-ticks"><span>0</span><span>50</span><span>100</span></div>

            {showLandCover && (
                <>
                    <div className="legend-sep" />
                    <h4>Land cover</h4>
                    <div className="legend-classes">
                        {LAND_COVER.map(([color, label]) => (
                            <div key={label}><span style={{ background: color }} />{label}</div>
                        ))}
                    </div>
                    <p className="legend-meta">Visible from zoom 13</p>
                </>
            )}

            {showConfidence && (
                <>
                    <div className="legend-sep" />
                    <h4>Model confidence</h4>
                    <div className="legend-classes">
                        {CONFIDENCE.map(([color, label]) => (
                            <div key={label}><span style={{ background: color }} />{label}</div>
                        ))}
                    </div>
                </>
            )}
        </aside>
    );
}
