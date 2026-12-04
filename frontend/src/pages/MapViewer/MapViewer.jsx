import { useState } from "react";

import GISMap from "../../components/GISMap/GISMap";
import WardInfoPanel from "../../components/WardInfoPanel/WardInfoPanel";
import { PageHead } from "../../components/ui/ui";

export default function MapViewer() {
    const [selectedWard, setSelectedWard] = useState(null);

    return (
        <div className="page map-page">
            <PageHead title="Map viewer" />
            <div className="map-shell">
                <div className="map-frame">
                    <GISMap onWardSelect={setSelectedWard} />
                </div>
                <WardInfoPanel ward={selectedWard} />
            </div>
        </div>
    );
}
