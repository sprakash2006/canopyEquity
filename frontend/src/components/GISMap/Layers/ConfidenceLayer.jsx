import { useEffect } from "react";
import { useMap } from "react-leaflet";
import parseGeoraster from "georaster";
import GeoRasterLayer from "georaster-layer-for-leaflet";
import proj4 from "proj4";
import { API_BASE_URL } from "../../../services/api";

window.proj4 = proj4;

export default function ConfidenceLayer() {
    const map = useMap();
    useEffect(() => {
        let layer; let disposed = false;
        (async () => {
            try {
                const response = await fetch(`${API_BASE_URL}/outputs/confidence_web.tif`);
                if (!response.ok) throw new Error("Confidence output is not available for this run.");
                const georaster = await parseGeoraster(await response.arrayBuffer());
                if (disposed) return;
                layer = new GeoRasterLayer({ georaster, opacity: .58, resolution: 256,
                    pixelValuesToColorFn: (values) => {
                        const value = Number(values?.[0]);
                        if (!Number.isFinite(value) || value <= 0) return null;
                        if (value >= .8) return "#15803d";
                        if (value >= .6) return "#f59e0b";
                        return "#dc2626";
                    } });
                layer.addTo(map);
            } catch (error) { console.error("Confidence layer error:", error); }
        })();
        return () => { disposed = true; if (layer && map.hasLayer(layer)) map.removeLayer(layer); };
    }, [map]);
    return null;
}
