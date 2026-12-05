import { GeoJSON } from "react-leaflet";
import { useEffect, useState, useRef } from "react";
import { API_BASE_URL } from "../../../services/api";
import { priorityInfo } from "../../ui/ui";
import { rampColor } from "../../Charts/impactRamp";

export default function WardLayer({

    onWardSelect

}) {

    const [geoData, setGeoData] = useState(null);

    const selectedLayer = useRef(null);

    // ==========================================================
    // LOAD WEB GEOJSON
    // ==========================================================

    useEffect(() => {

        fetch(`${API_BASE_URL}/outputs/ward_rankings_web.geojson`)

            .then((res) => {

                if (!res.ok) {

                    throw new Error("Failed to load GeoJSON");

                }

                return res.json();

            })

            .then((data) => {

                setGeoData(data);

            })

            .catch((err) => {

                console.error(err);

            });

    }, []);

    // ==========================================================
    // PRIORITY COLOR
    // ==========================================================

    // Class colour; if a ward has no class, colour it by its score on the
    // same green-to-red ramp rather than a flat grey.
    const getColor = (priority, score) =>
        priorityInfo(priority)?.color || (Number.isFinite(Number(score)) ? rampColor(Number(score)) : "#A9B2C7");

    // ==========================================================
    // DEFAULT STYLE
    // ==========================================================

    const style = (feature) => {

        const p = feature.properties;

        return {

            color: "#FFFAFA",

            weight: 1.2,

            fillColor: getColor(p.Priority || p.priority, p.Composite_Score ?? p.score),

            fillOpacity: 0.6

        };

    };

    // ==========================================================
    // FEATURE EVENTS
    // ==========================================================

    const onEachFeature = (feature, layer) => {

        const p = feature.properties;

        const esc = (v) => String(v ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
        const name = p.ward_name || p.Ward_Name || p.WARD_NAME || p.NAME || "Unknown ward";
        const priority = priorityInfo(p.Priority || p.priority)?.label || "--";
        const scoreText = Number(p.Composite_Score ?? p.score ?? 0).toFixed(2);

        layer.bindPopup(`
            <div style="min-width:200px">
                <div class="map-popup-title">${esc(name)}</div>
                <div class="map-popup-row"><span>Priority</span><strong>${esc(priority)}</strong></div>
                <div class="map-popup-row"><span>Priority score</span><strong>${scoreText}</strong></div>
            </div>
        `);

        layer.on({

            mouseover(e) {

                if (selectedLayer.current !== e.target) {

                    e.target.setStyle({

                        weight: 2.5,

                        fillOpacity: 0.8

                    });

                }

            },

            mouseout(e) {

                if (selectedLayer.current !== e.target) {

                    e.target.setStyle({

                        weight: 1.2,

                        fillOpacity: 0.6

                    });

                }

            },

            click(e) {

                // --------------------------------------
                // Reset previous selection
                // --------------------------------------

                if (selectedLayer.current) {

                    selectedLayer.current.setStyle({

                        weight: 1.2,

                        fillOpacity: 0.6,

                        color: "#FFFAFA"

                    });

                }

                // --------------------------------------
                // Highlight current ward
                // --------------------------------------

                selectedLayer.current = e.target;

                e.target.setStyle({

                    weight: 3,

                    color: "#010736",

                    fillOpacity: 0.85

                });

                // --------------------------------------
                // Zoom to ward
                // --------------------------------------

                e.target._map.fitBounds(

                    e.target.getBounds(),

                    {

                        padding: [40, 40]

                    }

                );

                // --------------------------------------
                // Update Right Panel
                // --------------------------------------

                if (onWardSelect) {

                    onWardSelect(p);

                }

            }

        });

    };

    if (!geoData) return null;

    return (

        <GeoJSON

            data={geoData}

            style={style}

            onEachFeature={onEachFeature}

        />

    );

}
