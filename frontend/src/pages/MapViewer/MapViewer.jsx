import "./MapViewer.css";

import GISMap from "../../components/GISMap/GISMap";
import WardInfoPanel from "../../components/WardInfoPanel/WardInfoPanel";
import { useState } from "react";

export default function MapViewer() {

    const [selectedWard, setSelectedWard] = useState(null);

    return (

        <div className="mapviewer-page">

            <div className="mapviewer-header">

                <h1>Canopy AI GIS Viewer</h1>

                <p>

                    Interactive Urban Tree Canopy Analysis

                </p>

            </div>

            <div className="mapviewer-body">

                <div className="map-section">

                <GISMap onWardSelect={setSelectedWard} />
                <WardInfoPanel ward={selectedWard} />

                </div>

            </div>

        </div>

    );

}
