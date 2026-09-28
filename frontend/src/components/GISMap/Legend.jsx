import "./Legend.css";

const classes = [
    ["#166534", "Existing canopy"],
    ["#cbbf9c", "Bare / other"],
    ["#64748b", "Built-up — excluded"],
    ["#d9a441", "Cropland — conditional"],
];

export default function Legend() {
    return (
        <aside className="legend" aria-label="Map legend">
            <div className="legend-kicker">CANOPYAI · MAP GUIDE</div>
            <h3 className="legend-title">Plantation priority</h3>
            <p className="legend-description">
                Higher scores identify plantable places with greater expected benefit.
            </p>
            <div className="legend-gradient" />
            <div className="legend-scale"><span>0 Low</span><span>50</span><span>100 High</span></div>
            <div className="legend-divider" />
            <h4>AI land cover</h4>
            <div className="legend-classes">
                {classes.map(([color, label]) => (
                    <div key={label}><span style={{ backgroundColor: color }} />{label}</div>
                ))}
            </div>
            <p className="legend-hint">Use Layers at top-right. Land cover appears from zoom 13.</p>
            <p className="legend-hint"><b>Confidence:</b> green ≥80%, amber 60–79%, red &lt;60%. This is model certainty, not accuracy.</p>
        </aside>
    );
}
