import Icon from "../Icon/Icon";
import { PriorityBadge } from "../ui/ui";

// Indian digit grouping; "--" when the field is missing (#28).
const num = (value, digits = 0) => {
    const n = Number(value);
    if (value === null || value === undefined || value === "" || !Number.isFinite(n)) return "--";
    return n.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });
};

function Stat({ icon, label, value, unit, wide = false }) {
    return (
        <div className={`ward-stat${wide ? " wide" : ""}`}>
            <span className="eyebrow"><Icon name={icon} size={13} />{label}</span>
            <strong title={value}>{value}</strong>
            {unit && <small>{unit}</small>}
        </div>
    );
}

export default function WardInfoPanel({ ward }) {
    if (!ward) {
        return (
            <aside className="card ward-panel empty">
                <span className="icon-tile lg"><Icon name="pin" size={22} /></span>
                <p>Select a ward on the map.</p>
            </aside>
        );
    }

    const name = ward.ward_name || ward.Ward_Name || ward.NAME || "Unknown ward";

    return (
        <aside className="card ward-panel">
            <div className="ward-head">
                <span className="icon-tile"><Icon name="pin" size={18} /></span>
                <div>
                    <div className="ward-name" title={name}>{name}</div>
                    <PriorityBadge value={ward.Priority} />
                </div>
            </div>

            <div className="ward-stats">
                <Stat icon="target" label="Priority score" value={num(ward.Composite_Score, 1)} />
                <Stat icon="tree" label="Trees" value={num(ward.Recommended_Trees)}
                    unit={Number(ward.Street_Trees) > 0 ? `${num(ward.Street_Trees)} on streets` : undefined} />
                <Stat
                    icon="rupee"
                    label="Budget"
                    value={ward.Estimated_Budget != null ? `₹${num(ward.Estimated_Budget)}` : "--"}
                    wide
                />
                <Stat icon="leaf" label="Carbon" value={num(ward.Annual_CO2_Tons, 1)} unit="t CO₂/yr at maturity" />
                <Stat icon="thermometer" label="Cooling" value={num(ward.Estimated_Cooling_C ?? ward.Cooling_Effect, 2)} unit="°C, estimated" />
            </div>

            <div className="ward-text">
                {ward.Why_This_Ward && (
                    <div>
                        <span className="eyebrow">Drivers</span>
                        <p>{ward.Why_This_Ward}</p>
                    </div>
                )}
                <div>
                    <span className="eyebrow">Water feasibility</span>
                    <p>{ward.Water_Class || "--"}</p>
                </div>
                <div>
                    <span className="eyebrow">Species, open land</span>
                    <p>{ward.Recommended_Species || "--"}</p>
                </div>
                {typeof ward.Street_Species === "string" && ward.Street_Species && (
                    <div>
                        <span className="eyebrow">Species, streets</span>
                        <p>{ward.Street_Species}</p>
                    </div>
                )}
                {ward.Absolute_Need_Score != null && (
                    <div>
                        <span className="eyebrow">Absolute need (fixed scale)</span>
                        <p>{num(ward.Absolute_Need_Score, 1)} / 100</p>
                    </div>
                )}
            </div>
        </aside>
    );
}
