import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { MapContainer, TileLayer, GeoJSON, ZoomControl, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";

import { getImpactSources, getImpactHexagons } from "../../services/api";
import { PageHead, Card, Kpi, Note, Loading, Empty, fmt } from "../../components/ui/ui";
import { rampColor, RampLegend } from "../../components/Charts/impactRamp";
import { sourceLabel, pickDefaultSource } from "./sources";

function FitTo({ data }) {
    const map = useMap();
    useEffect(() => {
        if (!data?.features?.length) return;
        const bounds = L.geoJSON(data).getBounds();
        if (bounds.isValid()) map.fitBounds(bounds, { padding: [16, 16] });
    }, [map, data]);
    return null;
}

export default function ImpactHexagons() {
    const navigate = useNavigate();
    const [sources, setSources] = useState(null);
    const [source, setSource] = useState(null);
    const [data, setData] = useState(null);
    const [error, setError] = useState("");
    const [loading, setLoading] = useState(false);

    useEffect(() => {
        getImpactSources()
            .then((r) => {
                const list = r.data.sources || [];
                setSources(list);
                setSource(pickDefaultSource(list));
            })
            .catch(() => setError("Impact sources unavailable."));
    }, []);

    useEffect(() => {
        if (!source) return;
        setLoading(true);
        setError("");
        getImpactHexagons(source)
            .then((r) => setData(r.data))
            .catch((e) => {
                setData(null);
                setError(e.response?.data?.detail || "Hexagons unavailable.");
            })
            .finally(() => setLoading(false));
    }, [source]);

    const features = data?.features || [];
    const max = useMemo(() => Math.max(0, ...features.map((f) => f.properties.mean_score)), [features]);
    const plantable = features.length
        ? features.reduce((s, f) => s + f.properties.plantable_share, 0) / features.length
        : null;
    const current = sources?.find((s) => s.source === source);
    const currentEmpty = sources?.find((s) => s.source === "current")?.has_scores === false;

    const open = (id) => navigate(`/impact/${id}?source=${encodeURIComponent(source)}`);

    const style = (feature) => ({
        color: "#FFFAFA",
        weight: 0.8,
        fillColor: rampColor(feature.properties.mean_score, max),
        fillOpacity: 0.78,
    });

    const onEach = (feature, layer) => {
        const p = feature.properties;
        layer.bindTooltip(
            `<strong>#${p.rank}</strong> · mean ${p.mean_score.toFixed(1)} · plantable ${(p.plantable_share * 100).toFixed(0)}%`,
            { sticky: true, className: "hex-tooltip" }
        );
        layer.on({
            mouseover: (e) => e.target.setStyle({ weight: 2.2, color: "#010736" }),
            mouseout: (e) => e.target.setStyle({ weight: 0.8, color: "#FFFAFA" }),
            click: () => open(p.id),
        });
    };

    return (
        <div className="page">
            <PageHead title="Impact hexagons" meta={current ? sourceLabel(current) : undefined}>
                {sources && sources.length > 0 && (
                    <label className="field inline-field">
                        <span className="field-label">Run</span>
                        <select className="input" value={source || ""} onChange={(e) => setSource(e.target.value)}>
                            {sources.map((s) => (
                                <option key={s.source} value={s.source}>{sourceLabel(s)}</option>
                            ))}
                        </select>
                    </label>
                )}
            </PageHead>

            {currentEmpty && source !== "current" && (
                <Note tone="gold" icon="alert">Current run has no impact scores above 0. Showing an archived run.</Note>
            )}
            {error && <Note tone="crimson" icon="alert">{error}</Note>}

            <section className="grid-4">
                <Kpi label="Hexagons" value={data ? fmt(features.length) : "…"} hint={data ? `${fmt(data.hex_area_ha, 1)} ha each` : undefined} />
                <Kpi label="Top hexagon mean" value={data ? fmt(max, 1) : "…"} hint="Score 0–100" tone="crimson" />
                <Kpi label="Avg plantable share" value={plantable != null ? `${fmt(plantable * 100, 0)}%` : "…"} />
                <Kpi label="Pixel size" value={current ? `${fmt(current.resolution_m)} m` : "…"} hint={current ? `${fmt(current.width)} × ${fmt(current.height)} px` : undefined} tone="gold" />
            </section>

            <div className="grid-main">
                <Card title="Mean impact score per hexagon" action={loading ? <Loading label="Aggregating" /> : null}>
                    <div className="map-frame hex-map">
                        <MapContainer center={[28.6, 77.2]} zoom={10} zoomControl={false} scrollWheelZoom preferCanvas={false} className="hex-leaflet">
                            <ZoomControl position="bottomright" />
                            <TileLayer attribution="© OpenStreetMap" url="https://tile.openstreetmap.org/{z}/{x}/{y}.png" />
                            {data && <GeoJSON key={source} data={data} style={style} onEachFeature={onEach} />}
                            <FitTo data={data} />
                        </MapContainer>
                        <div className="legend"><RampLegend max={max || 1} label="Mean score" /></div>
                    </div>
                </Card>

                <Card title="Top hexagons" flush>
                    {!data ? (
                        <div style={{ padding: 24 }}>{loading ? <Loading /> : <Empty>No hexagons.</Empty>}</div>
                    ) : (
                        <div className="table-wrap" style={{ maxHeight: 520 }}>
                            <table className="tbl">
                                <thead>
                                    <tr><th>#</th><th>Hexagon</th><th className="num">Mean</th><th className="num">Plantable</th></tr>
                                </thead>
                                <tbody>
                                    {features.slice(0, 25).map((f) => (
                                        <tr key={f.properties.id} className="clickable" onClick={() => open(f.properties.id)}>
                                            <td className="rank">{f.properties.rank}</td>
                                            <td>
                                                <span className="swatch-inline" style={{ background: rampColor(f.properties.mean_score, max) }} />
                                                <span className="mono">{f.properties.id}</span>
                                            </td>
                                            <td className="num">{f.properties.mean_score.toFixed(1)}</td>
                                            <td className="num">{(f.properties.plantable_share * 100).toFixed(0)}%</td>
                                        </tr>
                                    ))}
                                </tbody>
                            </table>
                        </div>
                    )}
                </Card>
            </div>
        </div>
    );
}
