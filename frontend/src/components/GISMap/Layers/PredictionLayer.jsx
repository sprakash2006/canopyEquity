import { useEffect, useState } from "react";
import { useMap } from "react-leaflet";
import parseGeoraster from "georaster";
import GeoRasterLayer from "georaster-layer-for-leaflet";
import proj4 from "proj4";
import { API_BASE_URL } from "../../../services/api";

window.proj4 = proj4;

// Semantic classes from the SegFormer model. This is deliberately separate
// from the red/yellow plantation-priority overlay.
const CLASS_COLOURS = {
    0: "#cbbf9c", // bare / other
    1: "#166534", // canopy
    2: "#64748b", // built-up
    3: "#d9a441", // cropland
};

export default function PredictionLayer() {
    const map = useMap();
    const [visibleAtZoom, setVisibleAtZoom] = useState(() => map.getZoom() >= 13);

    useEffect(() => {
        const updateVisibility = () => setVisibleAtZoom(map.getZoom() >= 13);
        map.on("zoomend", updateVisibility);
        return () => map.off("zoomend", updateVisibility);
    }, [map]);

    useEffect(() => {
        if (!visibleAtZoom) return undefined;

        let disposed = false;
        let rasterLayer = null;

        const loadPrediction = async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/outputs/canopy_prediction_web.tif`);
                if (!response.ok) throw new Error("AI land-cover output is not available yet.");

                const georaster = await parseGeoraster(await response.arrayBuffer());
                if (disposed) return;

                rasterLayer = new GeoRasterLayer({
                    georaster,
                    opacity: 0.68,
                    resolution: 256,
                    debugLevel: 0,
                    pixelValuesToColorFn: (values) => {
                        const value = Number(values?.[0]);
                        return Number.isInteger(value) ? CLASS_COLOURS[value] ?? null : null;
                    },
                });
                rasterLayer.addTo(map);
            } catch (error) {
                console.error("Land-cover layer error:", error);
            }
        };

        loadPrediction();
        return () => {
            disposed = true;
            if (rasterLayer && map.hasLayer(rasterLayer)) map.removeLayer(rasterLayer);
        };
    }, [map, visibleAtZoom]);

    return null;
}
