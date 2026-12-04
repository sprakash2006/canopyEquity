import { useEffect, useMemo, useRef, useState } from "react";
import { MapContainer, TileLayer, GeoJSON, ZoomControl, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { API_BASE_URL, getPlan, getPlanDefaults } from "../../services/api";
import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Kpi, Note, Loading, Badge, fmt } from "../../components/ui/ui";
import { PhasedPlanCard } from "../../components/Insights/Insights";

const FACTORS = [
    { key: "heat", label: "Heat", hint: "Land surface temperature" },
    { key: "canopy", label: "Canopy deficit", hint: "1 − canopy fraction" },
    { key: "vulnerability", label: "Vulnerability", hint: "Census UVI" },
    { key: "vegetation", label: "Vegetation deficit", hint: "1 − NDVI" },
];
const DEFAULT_WEIGHTS = { heat: 35, canopy: 30, vulnerability: 20, vegetation: 15 };

const STATUS = {
    selected: { label: "Selected", tone: "navy", color: "#22396F" },
    not_selected: { label: "Not selected", tone: "mist", color: "#A9B2C7" },
    water: { label: "Water > limit", tone: "crimson", color: "#7A2230" },
    invalid: { label: "No cost data", tone: "gold", color: "#9A7A26" },
};

function FitTo({ data }) {
    const map = useMap();
    useEffect(() => {
        if (!data?.features?.length) return;
        const bounds = L.geoJSON(data).getBounds();
        if (bounds.isValid()) map.fitBounds(bounds, { padding: [10, 10] });
    }, [map, data]);
    return null;
}

function download(name, text, type) {
    const url = URL.createObjectURL(new Blob([text], { type }));
    const a = document.createElement("a");
    a.href = url;
    a.download = name;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
}

const csvCell = (v) => (v === null || v === undefined ? "" : /[",\n]/.test(String(v)) ? `"${String(v).replace(/"/g, '""')}"` : String(v));

export default function Planner() {
    const [budget, setBudget] = useState(10000000);
    const [weights, setWeights] = useState(DEFAULT_WEIGHTS);
    const [waterOn, setWaterOn] = useState(true);
    const [waterLimit, setWaterLimit] = useState(200);
    const [solver, setSolver] = useState("exact");
    const [plan, setPlan] = useState(null);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);
    const [defaults, setDefaults] = useState(null);
    const [geo, setGeo] = useState(null);
    const requestId = useRef(0);

    useEffect(() => {
        getPlanDefaults().then((r) => setDefaults(r.data)).catch(() => {});
        fetch(`${API_BASE_URL}/outputs/ward_rankings_web.geojson`)
            .then((r) => (r.ok ? r.json() : null))
            .then(setGeo)
            .catch(() => setGeo(null));
    }, []);

    const totalWeight = Object.values(weights).reduce((a, b) => a + b, 0);

    useEffect(() => {
        const value = Number(budget);
        if (!Number.isFinite(value) || value <= 0) {
            setError("Enter a budget above 0.");
            return undefined;
        }
        if (totalWeight <= 0) {
            setError("Set at least one weight above 0.");
            return undefined;
        }
        const id = ++requestId.current;
        const timer = setTimeout(async () => {
            setBusy(true);
            try {
                const body = {
                    budget: value,
                    solver,
                    weights: Object.fromEntries(Object.entries(weights).map(([k, v]) => [k, v / 100])),
                    max_water_distance_m: waterOn ? Number(waterLimit) || 0 : null,
                };
                const response = await getPlan(body);
                if (id === requestId.current) {
                    setPlan(response.data);
                    setError("");
                }
            } catch (e) {
                if (id === requestId.current) {
                    const detail = e.response?.data?.detail;
                    setError(typeof detail === "string" ? detail : "Planner unavailable.");
                }
            } finally {
                if (id === requestId.current) setBusy(false);
            }
        }, 300);
        return () => clearTimeout(timer);
    }, [budget, weights, waterOn, waterLimit, solver, totalWeight]);

    const byName = useMemo(() => Object.fromEntries((plan?.wards || []).map((w) => [w.ward_name, w])), [plan]);
    const chosen = plan ? plan[solver] : null;

    const mapStyle = (feature) => {
        const w = byName[feature.properties?.ward_name];
        return {
            color: "#FFFAFA",
            weight: 0.8,
            fillColor: STATUS[w?.status]?.color || "#A9B2C7",
            fillOpacity: w?.status === "selected" ? 0.78 : 0.45,
        };
    };

    const onEachWard = (feature, layer) => {
        layer.on("mouseover", () => {
            const w = byName[feature.properties?.ward_name];
            if (!w) return;
            layer.bindTooltip(`<strong>${w.ward_name}</strong> · Score ${w.tpis.toFixed(1)} · ${STATUS[w.status].label}`, { sticky: true, className: "hex-tooltip" }).openTooltip();
        });
    };

    const exportCsv = () => {
        const head = ["rank", "ward_name", "tpis", ...FACTORS.map((f) => f.key), "trees", "cost_inr", "dist_to_water_m", "status", "selected_exact", "selected_greedy"];
        const rows = plan.wards.map((w) => [w.rank, w.ward_name, w.tpis, ...FACTORS.map((f) => w.factors[f.key]), w.trees, w.cost, w.dist_to_water_m, w.status, w.selected_exact, w.selected_greedy]);
        download("canopyai_plan.csv", [head, ...rows].map((r) => r.map(csvCell).join(",")).join("\n"), "text/csv");
    };

    const exportGeoJson = () => {
        const features = (geo?.features || []).map((f) => {
            const w = byName[f.properties?.ward_name];
            return { ...f, properties: { ward_name: f.properties?.ward_name, ...(w ? { rank: w.rank, tpis: w.tpis, trees: w.trees, cost_inr: w.cost, status: w.status, selected: w.status === "selected" } : {}) } };
        });
        download("canopyai_plan.geojson", JSON.stringify({ type: "FeatureCollection", features }), "application/geo+json");
    };

    return (
        <div className="page">
            <PageHead title="Plantation planner" meta={plan ? `${plan.counts.eligible} of ${plan.counts.wards} wards eligible` : undefined}>
                <div className="form-actions">
                    <button className="btn btn-secondary btn-sm" onClick={exportCsv} disabled={!plan}>
                        <Icon name="table" size={16} />Export CSV
                    </button>
                    <button className="btn btn-secondary btn-sm" onClick={exportGeoJson} disabled={!plan || !geo}>
                        <Icon name="map" size={16} />Export GeoJSON
                    </button>
                </div>
            </PageHead>

            <div className="planner-layout">
                <Card title="Controls" action={busy ? <Icon name="spinner" size={16} /> : null}>
                    <div className="form-stack">
                        <label className="field">
                            <span className="field-label">Sapling budget (₹)</span>
                            <input className="input" type="number" min="1" step="any" value={budget} onChange={(e) => setBudget(e.target.value)} />
                            <span className="faint" style={{ fontSize: 12 }}>₹{fmt(budget)}</span>
                        </label>

                        <div className="field">
                            <span className="field-label">Solver</span>
                            <div className="seg">
                                <button className={solver === "exact" ? "active" : ""} onClick={() => setSolver("exact")}>Exact (DP)</button>
                                <button className={solver === "greedy" ? "active" : ""} onClick={() => setSolver("greedy")}>Greedy</button>
                            </div>
                        </div>

                        <div className="field">
                            <label className="check-row">
                                <input type="checkbox" checked={waterOn} onChange={(e) => setWaterOn(e.target.checked)} />
                                <span className="field-label">Water infrastructure within</span>
                            </label>
                            <div className="inline-unit">
                                <input className="input w-sm" type="number" min="0" step="10" value={waterLimit} disabled={!waterOn} onChange={(e) => setWaterLimit(e.target.value)} />
                                <span className="muted">m</span>
                            </div>
                        </div>

                        <div className="field">
                            <div className="weights-head">
                                <span className="field-label">Score weights</span>
                                <button className="btn btn-ghost btn-sm" onClick={() => setWeights(DEFAULT_WEIGHTS)}>Reset</button>
                            </div>
                            {FACTORS.map((f) => (
                                <label className="weight-row" key={f.key}>
                                    <span className="weight-label">
                                        <span>{f.label}</span>
                                        <span className="mono faint">{totalWeight > 0 ? Math.round((weights[f.key] / totalWeight) * 100) : 0}%</span>
                                    </span>
                                    <input type="range" min="0" max="100" step="5" value={weights[f.key]}
                                           onChange={(e) => setWeights((w) => ({ ...w, [f.key]: Number(e.target.value) }))}
                                           aria-label={`${f.label} weight`} />
                                    <span className="faint weight-hint">{f.hint}</span>
                                </label>
                            ))}
                        </div>

                        {defaults?.missing_indicators?.length > 0 && (
                            <Note tone="gold" icon="info">
                                UVI uses {defaults.vulnerability_indicators.join(", ")}; missing from ward data: {defaults.missing_indicators.join(", ")}.
                            </Note>
                        )}
                    </div>
                </Card>

                <div className="planner-main">
                    {error && <Note tone="crimson" icon="alert">{error}</Note>}
                    {!plan && !error && <Loading label="Optimising" />}

                    {plan && chosen && (
                        <>
                            <section className="grid-4">
                                <Kpi label="Wards selected" value={fmt(chosen.wards)} hint={`${plan.counts.water_excluded} set aside for water`} tone="midnight" />
                                <Kpi label="Trees" value={fmt(chosen.trees)} />
                                <Kpi label="Cost" value={`₹${fmt(chosen.cost)}`} hint={`₹${fmt(chosen.remaining)} left`} tone="gold" />
                                <Kpi label="Priority score total" value={fmt(chosen.tpis_total, 1)} hint={solver === "exact" ? "Optimal" : `${fmt(plan.greedy_gap_pct, 2)}% below optimal`} />
                            </section>

                            <p className="finding" style={{ marginTop: 0 }}>
                                Exact: {fmt(plan.exact.wards)} wards, score {fmt(plan.exact.tpis_total, 1)} · Greedy: {fmt(plan.greedy.wards)} wards, score {fmt(plan.greedy.tpis_total, 1)}
                                {" "}· greedy gap <strong>{fmt(plan.greedy_gap_pct, 2)}%</strong> · DP cost unit ₹{fmt(plan.exact.cost_unit)}
                            </p>

                            <Card title="Selected wards">
                                <div className="map-frame planner-map">
                                    <MapContainer center={[28.62, 77.12]} zoom={10} zoomControl={false} scrollWheelZoom className="hex-leaflet">
                                        <ZoomControl position="bottomright" />
                                        <TileLayer attribution="© OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
                                        {geo && <GeoJSON key={JSON.stringify(plan.counts) + solver + plan.exact.tpis_total + plan.greedy.tpis_total} data={geo} style={mapStyle} onEachFeature={onEachWard} />}
                                        <FitTo data={geo} />
                                    </MapContainer>
                                    <div className="legend">
                                        <div className="legend-classes" style={{ gridTemplateColumns: "1fr" }}>
                                            {["selected", "not_selected", "water"].map((k) => (
                                                <div key={k}><span style={{ background: STATUS[k].color }} />{STATUS[k].label.replace("limit", `${waterLimit} m`)}</div>
                                            ))}
                                        </div>
                                    </div>
                                </div>
                            </Card>

                            <Card title="Ward ranking" flush>
                                <div className="table-wrap" style={{ maxHeight: 480 }}>
                                    <table className="tbl">
                                        <thead>
                                            <tr>
                                                <th>#</th><th>Ward</th><th className="num">Priority score</th>
                                                {FACTORS.map((f) => <th key={f.key} className="num">{f.label}</th>)}
                                                <th className="num">Trees</th><th className="num">Cost (₹)</th><th className="num">Water (m)</th><th>Status</th>
                                            </tr>
                                        </thead>
                                        <tbody>
                                            {plan.wards.map((w) => (
                                                <tr key={w.ward_name}>
                                                    <td className="rank">{w.rank}</td>
                                                    <td className="cell-ellipsis" title={w.ward_name}>{w.ward_name}</td>
                                                    <td className="num"><strong>{w.tpis.toFixed(1)}</strong></td>
                                                    {FACTORS.map((f) => <td key={f.key} className="num">{w.factors[f.key] == null ? "--" : w.factors[f.key].toFixed(2)}</td>)}
                                                    <td className="num">{fmt(w.trees)}</td>
                                                    <td className="num">{fmt(w.cost)}</td>
                                                    <td className="num">{w.dist_to_water_m == null ? "--" : fmt(w.dist_to_water_m)}</td>
                                                    <td><Badge tone={STATUS[w.status].tone}>{STATUS[w.status].label.replace("limit", `${waterLimit} m`)}</Badge></td>
                                                </tr>
                                            ))}
                                        </tbody>
                                    </table>
                                </div>
                            </Card>
                        </>
                    )}

                    <PhasedPlanCard />
                </div>
            </div>
        </div>
    );
}
