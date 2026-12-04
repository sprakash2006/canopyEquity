import { useEffect, useState } from "react";

import { getStatus } from "../../services/api";
import { PageHead, Card, Badge } from "../../components/ui/ui";

const FILES = [
    ["prediction", "Canopy prediction"],
    ["dashboard", "Dashboard data"],
    ["statistics", "Area statistics"],
    ["recommendations", "Recommendations"],
    ["ward_rankings", "Ward rankings"],
];

export default function Settings() {
    const [status, setStatus] = useState(null);
    const [offline, setOffline] = useState(false);

    useEffect(() => {
        getStatus().then((r) => setStatus(r.data)).catch(() => setOffline(true));
    }, []);

    return (
        <div className="page">
            <PageHead title="Settings" />
            <div className="grid-2">
                <Card title="Connection">
                    <dl className="dl">
                        <div><dt>Backend</dt><dd>{offline ? <Badge tone="crimson">Offline</Badge> : status ? <Badge>Online</Badge> : "…"}</dd></div>
                        <div><dt>API key</dt><dd>{import.meta.env.VITE_CANOPY_API_KEY ? "Configured" : "Not set"}</dd></div>
                        <div><dt>Pipeline version</dt><dd>{status?.pipeline_version || "--"}</dd></div>
                    </dl>
                </Card>
                <Card title="Output files">
                    <dl className="dl">
                        {FILES.map(([key, label]) => (
                            <div key={key}>
                                <dt>{label}</dt>
                                <dd>{status ? <Badge tone={status.files?.[key] ? "navy" : "mist"}>{status.files?.[key] ? "Present" : "Missing"}</Badge> : "…"}</dd>
                            </div>
                        ))}
                    </dl>
                </Card>
            </div>
        </div>
    );
}
