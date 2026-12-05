import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { MapContainer, TileLayer, GeoJSON, ZoomControl, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { ResponsiveContainer, BarChart, Bar, Cell, XAxis, YAxis, CartesianGrid, Tooltip } from "recharts";

import { getImpactPixels } from "../../services/api";
import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Kpi, Note, Loading, fmt } from "../../components/ui/ui";
import { rampRgb, rampColor, RampLegend } from "../../components/Charts/impactRamp";
import { AXIS_TICK, AXIS_LINE, GRID, CURSOR } from "../../components/Charts/theme";

// Paint the pixel grid onto a canvas: 0 = not plantable (mist), null = outside.
function paint(canvas, values) {
    const h = values.length;
    const w = values[0]?.length || 0;
    canvas.width = w;
    canvas.height = h;
    const ctx = canvas.getContext("2d");
    const img = ctx.createImageData(w, h);
    for (let y = 0; y < h; y += 1) {
        for (let x = 0; x < w; x += 1) {
            const v = values[y][x];
            const i = (y * w + x) * 4;
            if (v === null || v === undefined) {
                img.data[i + 3] = 0;
            } else if (v <= 0) {
                img.data.set([169, 178, 199, 150], i);
            } else {
                const [r, g, b] = rampRgb(v / 100);
                img.data.set([r, g, b, 235], i);
            }
        }
    }
    ctx.putImageData(img, 0, 0);
}

function PixelOverlay({ data, url }) {
    const map = useMap();
    useEffect(() => {
        if (!data || !url) return undefined;
        const b = data.bounds;
        const bounds = [[b.south, b.west], [b.north, b.east]];
        const layer = L.imageOverlay(url, bounds, { className: "impact-heatmap-image", opacity: 0.9 }).addTo(map);
        map.fitBounds(bounds, { padding: [12, 12] });
        return () => { map.removeLayer(layer); };
    }, [map, data, url]);
    return null;
}

export default function ImpactPixels() {
    const { hexId } = useParams();
    const [params] = useSearchParams();
    const source = params.get("source") || "current";

    const [data, setData] = useState(null);
    const [error, setError] = useState("");
    const [url, setUrl] = useState("");
    const [hover, setHover] = useState(null);
    const [satellite, setSatellite] = useState(true);
    const canvasRef = useRef(null);

    useEffect(() => {
        setData(null);
        setError("");
        getImpactPixels(source, hexId)
            .then((r) => setData(r.data))
            .catch((e) => setError(e.response?.data?.detail || "Pixel scores unavailable."));
    }, [source, hexId]);

    useEffect(() => {
        if (!data || !canvasRef.current) return;
        paint(canvasRef.current, data.values);
        setUrl(canvasRef.current.toDataURL("image/png"));
    }, [data]);

    const histogram = useMemo(
        () => (data?.histogram || []).map((b) => ({ name: `${b.from}–${b.to}`, count: b.count, mid: (Number(b.from) + Number(b.to)) / 2 })),
        [data]
    );

    const onMove = (event) => {
        if (!data) return;
        const rect = event.currentTarget.getBoundingClientRect();
        const x = Math.floor(((event.clientX - rect.left) / rect.width) * data.width);
        const y = Math.floor(((event.clientY - rect.top) / rect.height) * data.height);
        const v = data.values[y]?.[x];
        setHover(v === null || v === undefined ? null : { x, y, v });
    };

    const s = data?.stats;

    return (
        <div className="page">
            <PageHead title={`Hexagon ${hexId}`} meta={data ? `${fmt(data.width)} × ${fmt(data.height)} px · ${fmt(data.pixel_size_m)} m pixels` : undefined}>
                <Link to="/impact" className="btn btn-secondary btn-sm">
                    <Icon name="chevron-left" size={16} />
                    All hexagons
                </Link>
            </PageHead>

            {error && <Note tone="crimson" icon="alert">{error}</Note>}
            {!data && !error && <Loading label="Loading pixels" />}

            <section className="grid-4">
                <Kpi label="Mean score" value={s ? fmt(s.mean_score, 1) : "…"} hint="All valid pixels" tone="crimson" />
                <Kpi label="Plantable mean" value={s ? fmt(s.plantable_mean, 1) : "…"} hint="Pixels with score > 0" />
                <Kpi label="90th percentile" value={s ? fmt(s.p90_score, 1) : "…"} hint={s ? `Max ${fmt(s.max_score, 1)}` : undefined} tone="gold" />
                <Kpi
                    label="Plantable pixels"
                    value={s ? fmt(s.plantable_pixels) : "…"}
                    hint={s ? `${fmt((s.plantable_pixels / s.pixels) * 100, 0)}% of ${fmt(s.area_ha, 1)} ha` : undefined}
                />
            </section>

            <div className="grid-2">
                <Card
                    title="Pixel impact on basemap"
                    action={
                        <div className="seg">
                            <button className={!satellite ? "active" : ""} onClick={() => setSatellite(false)}>Streets</button>
                            <button className={satellite ? "active" : ""} onClick={() => setSatellite(true)}>Satellite</button>
                        </div>
                    }
                >
                    <div className="map-frame pixel-map">
                        <MapContainer center={[28.6, 77.2]} zoom={13} zoomControl={false} scrollWheelZoom className="hex-leaflet">
                            <ZoomControl position="bottomright" />
                            <TileLayer
                                key={satellite ? "sat" : "osm"}
                                attribution={satellite ? "Google Satellite" : "© OpenStreetMap"}
                                url={satellite ? "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}" : "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
                            />
                            {data && <GeoJSON key={hexId} data={data.hexagon} style={{ color: "#010736", weight: 2, fill: false }} />}
                            <PixelOverlay data={data} url={url} />
                        </MapContainer>
                    </div>
                </Card>

                <Card
                    title="Pixel grid"
                    action={
                        <span className="mono hover-readout">
                            {hover ? `x ${hover.x} · y ${hover.y} · ${hover.v.toFixed(1)}` : "Hover a pixel"}
                        </span>
                    }
                >
                    <div className="pixel-grid">
                        <canvas ref={canvasRef} onMouseMove={onMove} onMouseLeave={() => setHover(null)} />
                    </div>
                    <div style={{ marginTop: 14 }}>
                        <RampLegend max={100} label="Impact score per pixel" />
                    </div>
                </Card>
            </div>

            <Card title="Score distribution">
                <div className="chart-box" style={{ height: 240 }}>
                    <ResponsiveContainer width="100%" height="100%">
                        <BarChart data={histogram} margin={{ top: 6, right: 8, left: 0, bottom: 4 }}>
                            <CartesianGrid {...GRID} />
                            <XAxis dataKey="name" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} interval={0} />
                            <YAxis tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} width={56} />
                            <Tooltip cursor={CURSOR} isAnimationActive={false} content={<HistTooltip />} />
                            <Bar dataKey="count" radius={[3, 3, 0, 0]} isAnimationActive={false}>
                                {histogram.map((b) => <Cell key={b.name} fill={rampColor(b.mid)} />)}
                            </Bar>
                        </BarChart>
                    </ResponsiveContainer>
                </div>
                {s && (
                    <p className="finding">
                        {fmt(s.pixels - s.plantable_pixels)} of {fmt(s.pixels)} pixels score 0 (not plantable); plantable pixels average {fmt(s.plantable_mean, 1)}.
                    </p>
                )}
            </Card>
        </div>
    );
}

function HistTooltip({ active, payload, label }) {
    if (!active || !payload?.length) return null;
    return (
        <div className="chart-tooltip">
            <span>Score {label}</span>
            <strong>{fmt(payload[0].value)} px</strong>
        </div>
    );
}
