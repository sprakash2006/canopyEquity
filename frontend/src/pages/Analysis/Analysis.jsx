import { Link } from "react-router-dom";

import Icon from "../../components/Icon/Icon";
import ProgressTracker from "../../components/Progress/ProgressTracker";
import { PageHead, Card } from "../../components/ui/ui";
import { LAND_COVER } from "../../components/GISMap/Legend";

const FLOW = [
    { icon: "satellite", title: "Imagery", sub: "Sentinel-2, 13 bands" },
    { icon: "analysis", title: "Segmentation", sub: "Per-pixel land cover" },
    { icon: "raster", title: "Impact raster", sub: "Score 0–100 per pixel" },
    { icon: "ranking", title: "Ward ranking", sub: "Priority score per ward" },
    { icon: "tree", title: "Plantation plan", sub: "Budget-constrained" },
];

const OUTPUTS = [
    ["raster", "Canopy prediction", "GeoTIFF"],
    ["raster", "Impact score", "GeoTIFF"],
    ["raster", "Plantability", "GeoTIFF"],
    ["map", "Ward ranking", "GeoJSON"],
    ["table", "Recommendations", "CSV"],
    ["table", "Optimised plan", "CSV"],
];

export default function Analysis() {
    return (
        <div className="page">
            <PageHead title="AI analysis" />

            <Card title="Pipeline">
                <div className="flow">
                    {FLOW.map((node, i) => (
                        <div className="flow-node" key={node.title}>
                            <span className="icon-tile"><Icon name={node.icon} size={18} /></span>
                            <div>
                                <span className="sb-num">{String(i + 1).padStart(2, "0")}</span>
                                <strong>{node.title}</strong>
                                <span className="row-item-sub" style={{ display: "block" }}>{node.sub}</span>
                            </div>
                        </div>
                    ))}
                </div>
            </Card>

            <div className="grid-3">
                <Card title="Model">
                    <dl className="dl">
                        <div><dt>Architecture</dt><dd>SegFormer-B0</dd></div>
                        <div><dt>Input</dt><dd>13 bands, 10 m</dd></div>
                        <div><dt>Tile size</dt><dd>256 × 256 px</dd></div>
                        <div><dt>Classes</dt><dd>4</dd></div>
                    </dl>
                    <div className="legend-classes" style={{ marginTop: 12 }}>
                        {LAND_COVER.map(([color, label]) => (
                            <div key={label}><span style={{ background: color }} />{label}</div>
                        ))}
                    </div>
                </Card>

                <Card title="Run status">
                    <ProgressTracker />
                </Card>

                <Card
                    title="Outputs"
                    action={<Link to="/downloads" className="btn btn-ghost btn-sm">Downloads<Icon name="arrow-right" size={16} /></Link>}
                >
                    <div className="dl">
                        {OUTPUTS.map(([icon, name, type]) => (
                            <div key={name}>
                                <dt style={{ display: "flex", alignItems: "center", gap: 8, color: "#000" }}>
                                    <Icon name={icon} size={16} style={{ color: "#22396F" }} />{name}
                                </dt>
                                <dd className="faint" style={{ fontWeight: 500 }}>{type}</dd>
                            </div>
                        ))}
                    </div>
                </Card>
            </div>
        </div>
    );
}
