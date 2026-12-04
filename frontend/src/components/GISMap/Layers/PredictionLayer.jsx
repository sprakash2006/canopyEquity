import { useEffect, useState } from "react";
import { useMap } from "react-leaflet";
import parseGeoraster from "georaster";
import GeoRasterLayer from "georaster-layer-for-leaflet";
import proj4 from "proj4";
import { API_BASE_URL } from "../../../services/api";

window.proj4 = proj4;

// Semantic classes from the SegFormer model. This is deliberately separate
// from the plantation-priority overlay; colours match Legend.jsx.
const CLASS_COLOURS = {
    0: "#FCF1D0", // bare / other
    1: "#22396F", // canopy
    2: "#383A3F", // built-up
    3: "#9A7A26", // cropland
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
