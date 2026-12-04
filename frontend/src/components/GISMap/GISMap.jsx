import "leaflet/dist/leaflet.css";
import { MapContainer, TileLayer, ZoomControl, ScaleControl, useMap } from "react-leaflet";
import { useEffect, useState } from "react";
import PredictionLayer from "./Layers/PredictionLayer";
import ImpactHeatmapLayer from "./Layers/ImpactHeatmapLayer";
import WardLayer from "./Layers/WardLayer";
import ConfidenceLayer from "./Layers/ConfidenceLayer";
import Legend from "./Legend";

function MapResizeHandler() {
    const map = useMap();
    useEffect(() => {
        const resize = () => setTimeout(() => map.invalidateSize({ animate: false }), 100);
        resize();
        window.addEventListener("resize", resize);
        const observer = new ResizeObserver(resize);
        observer.observe(map.getContainer());
        return () => { window.removeEventListener("resize", resize); observer.disconnect(); };
    }, [map]);
    return null;
}

export default function GISMap({ onWardSelect }) {
    const [showImpact, setShowImpact] = useState(true);
    const [showLandCover, setShowLandCover] = useState(false);
    const [showWards, setShowWards] = useState(true);
    const [showConfidence, setShowConfidence] = useState(false);
    const [satellite, setSatellite] = useState(false);

    return (
        <div className="gis-map-container">
            <MapContainer
                center={[28.6139, 77.2090]}
                zoom={11}
                zoomControl={false}
                scrollWheelZoom
                preferCanvas
                className="canopy-leaflet-map"
                style={{ width: "100%", height: "100%", minHeight: "0" }}
            >
                <MapResizeHandler />
                <ZoomControl position="bottomright" />
                <ScaleControl position="bottomleft" />
                <TileLayer
                    attribution={satellite ? "Google Satellite" : "© OpenStreetMap"}
                    url={satellite
                        ? "https://mt1.google.com/vt/lyrs=s&x={x}&y={y}&z={z}"
                        : "https://tile.openstreetmap.org/{z}/{x}/{y}.png"}
                />

                <div className="gis-layer-panel" role="group" aria-label="Map layers">
                    <span className="eyebrow">Layers</span>
                    <label><input type="checkbox" checked={showImpact} onChange={(e) => setShowImpact(e.target.checked)} /> Plantation priority</label>
                    <label><input type="checkbox" checked={showLandCover} onChange={(e) => setShowLandCover(e.target.checked)} /> Land cover</label>
                    <label><input type="checkbox" checked={showWards} onChange={(e) => setShowWards(e.target.checked)} /> Ward boundaries</label>
                    <label><input type="checkbox" checked={showConfidence} onChange={(e) => setShowConfidence(e.target.checked)} /> Model confidence</label>
                    <label><input type="checkbox" checked={satellite} onChange={(e) => setSatellite(e.target.checked)} /> Satellite basemap</label>
                </div>

                {showImpact && <ImpactHeatmapLayer />}
                {showLandCover && <PredictionLayer />}
                {showWards && <WardLayer onWardSelect={onWardSelect} />}
                {showConfidence && <ConfidenceLayer />}
                <Legend showLandCover={showLandCover} showConfidence={showConfidence} />
            </MapContainer>
        </div>
    );
}
