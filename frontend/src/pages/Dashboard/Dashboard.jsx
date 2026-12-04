import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { getDashboard, getStatus } from "../../services/api";

import GISMap from "../../components/GISMap/GISMap";
import Analytics from "../../components/Analytics/Analytics";
import ProgressTracker from "../../components/Progress/ProgressTracker";
import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Kpi, Badge } from "../../components/ui/ui";

export default function Dashboard() {
    const [summary, setSummary] = useState({});
    const [dashboard, setDashboard] = useState([]);
    const [loading, setLoading] = useState(true);
    const [backendStatus, setBackendStatus] = useState("Offline");

    const loadDashboard = async () => {
        try {
            const status = await getStatus();
            if (status.status === 200) setBackendStatus("Online");

            const response = await getDashboard();
            setSummary(response.data.summary || {});
            setDashboard(response.data.dashboard || []);
        } catch (error) {
            console.error("Dashboard Error:", error);
            setBackendStatus("Offline");
        } finally {
            setLoading(false);
        }
    };

    useEffect(() => {
        loadDashboard();
        const interval = setInterval(loadDashboard, 10000);
        return () => clearInterval(interval);
    }, []);

    const score = (value) => (value === undefined || value === null ? "--" : Number(value).toFixed(2));
    const show = (value) => (loading ? "…" : value);

    return (
        <div className="page">
            <PageHead title="Dashboard">
                <Badge tone={backendStatus === "Online" ? "navy" : "crimson"}>Backend {backendStatus.toLowerCase()}</Badge>
            </PageHead>

            <section className="grid-4">
                <Kpi label="Wards analysed" value={show(summary.total_wards ?? "--")} />
                <Kpi label="Top priority ward" value={show(summary.top_ward ?? "--")} hint={`Score ${score(summary.highest_score)}`} tone="midnight" />
                <Kpi label="Average score" value={show(score(summary.average_score))} hint="City mean" />
                <Kpi label="Lowest score" value={show(score(summary.lowest_score))} tone="gold" />
            </section>

            <div className="grid-main">
                <Card
                    title="Plantation priority map"
                    action={
                        <Link to="/map" className="btn btn-ghost btn-sm">
                            Open map
                            <Icon name="arrow-right" size={16} />
                        </Link>
                    }
                >
                    <div className="map-frame dash">
                        <GISMap />
                    </div>
                </Card>
                <Card title="Pipeline">
                    <ProgressTracker />
                </Card>
            </div>

            <Analytics dashboard={dashboard} summary={summary} />
        </div>
    );
}
