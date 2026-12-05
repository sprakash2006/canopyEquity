import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import {
    getDashboard,
    getStatus,
    getRuns,
    getLandSummary,
    getModelEvaluation,
    getCoolingModel,
    getRecommendations,
} from "../../services/api";

import GISMap from "../../components/GISMap/GISMap";
import Analytics from "../../components/Analytics/Analytics";
import ProgressTracker from "../../components/Progress/ProgressTracker";
import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Kpi, Badge, PriorityBadge, fmt } from "../../components/ui/ui";

const data = async (request) => {
    try {
        return (await request()).data;
    } catch {
        return null;
    }
};

const pct = (v) => (v == null ? "--" : `${(Number(v) * 100).toFixed(1)}%`);

export default function Dashboard() {
    const [state, setState] = useState({ summary: {}, dashboard: [], plan: {} });
    const [extra, setExtra] = useState({});
    const [loading, setLoading] = useState(true);
    const [backendStatus, setBackendStatus] = useState("Offline");

    // Ward scores and backend status refresh every 10 s. The run outputs
    // (loadExtra) reload only when a new run appears.
    const loadDashboard = async () => {
        try {
            const status = await getStatus();
            if (status.status === 200) setBackendStatus("Online");
            const response = await getDashboard();
            setState({
                summary: response.data.summary || {},
                dashboard: response.data.dashboard || [],
                plan: response.data.plan || {},
            });
        } catch (error) {
            console.error("Dashboard Error:", error);
            setBackendStatus("Offline");
        } finally {
            setLoading(false);
        }
    };

    const loadExtra = async () => {
        const [runs, land, evaluation, cooling, recs] = await Promise.all([
            data(getRuns), data(getLandSummary), data(getModelEvaluation), data(getCoolingModel), data(getRecommendations),
        ]);
        if (!runs) return false;          // backend not reachable yet; try again on the next tick
        setExtra({
            lastRun: runs.runs?.[0] || null,
            land: land?.available ? land : null,
            evaluation: evaluation?.available === false ? null : evaluation,
            cooling: cooling?.available === false || cooling?.usable === false ? null : cooling,
            recs: recs?.recommendations || [],
        });
        return true;
    };

    useEffect(() => {
        let loadedRun;                    // undefined until the run outputs have loaded once
        const tick = async () => {
            loadDashboard();
            // Reload the run outputs when they failed to load or a newer run finished.
            const latest = await data(getRuns);
            const runId = latest?.runs?.[0]?.run_id ?? null;
            if (latest && runId !== loadedRun && (await loadExtra())) loadedRun = runId;
        };
        tick();
        const interval = setInterval(tick, 10000);
        return () => clearInterval(interval);
    }, []);

    const { summary, dashboard, plan } = state;
    const { lastRun, land, evaluation, cooling, recs = [] } = extra;
    const show = (value) => (loading ? "…" : value);

    const test = evaluation?.test || evaluation?.holdout;
    const slope = cooling?.slope_c_per_canopy_share;
    const trees = plan.total_trees ?? (land ? (land.ground_trees || 0) + (land.street_trees || 0) : null);
    const topWards = [...recs]
        .sort((a, b) => Number(a.Final_Rank ?? a.Rank) - Number(b.Final_Rank ?? b.Rank))
        .slice(0, 8);

    return (
        <div className="page">
            <PageHead
                title="Dashboard"
                meta={lastRun?.completed_at
                    ? `Results from the run finished ${new Date(lastRun.completed_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" })}`
                    : undefined}
            >
                <Badge tone={backendStatus === "Online" ? "navy" : "crimson"}>Backend {backendStatus.toLowerCase()}</Badge>
            </PageHead>

            {/* What the plan delivers. */}
            <section className="grid-4">
                <Kpi
                    label="Trees planned"
                    value={show(fmt(trees))}
                    hint={land ? `${fmt(land.ground_trees)} open land · ${fmt(land.street_trees)} street` : undefined}
                    tone="midnight"
                />
                <Kpi
                    label="Budget"
                    value={show(plan.total_budget != null ? `₹${fmt(plan.total_budget / 1e7, 2)} cr` : "--")}
                    hint={plan.total_budget && trees ? `about ₹${fmt(plan.total_budget / trees)} per tree` : undefined}
                />
                <Kpi
                    label="CO₂ absorbed"
                    value={show(plan.annual_co2_tons != null ? `${fmt(plan.annual_co2_tons)} t/yr` : "--")}
                    hint={plan.ten_year_co2_tons != null ? `${fmt(plan.ten_year_co2_tons)} t over 10 years` : undefined}
                />
                <Kpi
                    label="Plantable land"
                    value={show(land?.plantable_km2 != null ? `${fmt(land.plantable_km2, 1)} km²` : "--")}
                    hint={land?.plantable_public_km2 != null ? `${fmt(land.plantable_public_km2, 1)} km² public` : undefined}
                    tone="gold"
                />
            </section>

            {/* How the city stands and how far to trust it. */}
            <section className="grid-4">
                <Kpi
                    label="Top priority ward"
                    value={show(summary.top_ward ?? "--")}
                    hint={`Priority score ${summary.highest_score != null ? Number(summary.highest_score).toFixed(1) : "--"} of ${fmt(summary.total_wards)} wards`}
                    tone="crimson"
                />
                <Kpi
                    label="Absolute need"
                    value={show(summary.absolute_need_mean != null ? `${Number(summary.absolute_need_mean).toFixed(1)} / 100` : "--")}
                    hint={summary.absolute_need_max != null ? `City mean; worst ward ${Number(summary.absolute_need_max).toFixed(1)}` : "City mean"}
                />
                <Kpi
                    label="Cooling per +10% canopy"
                    value={show(slope != null ? `${(Math.abs(slope) / 10).toFixed(2)} °C` : "--")}
                    hint={cooling?.r2 != null ? `Fit across wards, r² ${Number(cooling.r2).toFixed(2)}` : undefined}
                />
                <Kpi
                    label="Model accuracy, unseen land"
                    value={show(pct(test?.pixel_accuracy))}
                    hint={test ? `Mean IoU ${pct(test.mean_iou)} · trees ${pct(test.per_class_iou?.tree)}` : undefined}
                />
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
                    <ProgressTracker lastRun={lastRun} />
                </Card>
            </div>

            <Card
                title="Plant here first"
                sub="Highest-priority wards, with the trees and species planned for each"
                flush
                action={
                    <Link to="/recommendations" className="btn btn-ghost btn-sm">
                        All recommendations
                        <Icon name="arrow-right" size={16} />
                    </Link>
                }
            >
                {topWards.length === 0 ? (
                    <div className="empty">{loading ? "Loading…" : "No recommendations yet. Run an analysis first."}</div>
                ) : (
                    <div className="table-wrap">
                        <table className="tbl">
                            <thead>
                                <tr>
                                    <th>Rank</th><th>Ward</th><th>Priority</th>
                                    <th className="num">Need</th><th className="num">Trees</th>
                                    <th className="num">Budget</th><th>Species</th>
                                </tr>
                            </thead>
                            <tbody>
                                {topWards.map((w) => (
                                    <tr key={w.ward_name}>
                                        <td className="rank">{w.Final_Rank ?? w.Rank}</td>
                                        <td className="cell-ellipsis" title={w.ward_name}>{w.ward_name}</td>
                                        <td><PriorityBadge value={w.Priority} /></td>
                                        <td className="num">{fmt(w.Absolute_Need_Score, 1)}</td>
                                        <td className="num">{fmt(w.Recommended_Trees)}</td>
                                        <td className="num">₹{fmt(Number(w.Estimated_Budget) / 1e5, 1)} L</td>
                                        <td className="cell-ellipsis" title={w.Recommended_Species}>{w.Recommended_Species || "--"}</td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                )}
            </Card>

            <Analytics dashboard={dashboard} summary={summary} />
        </div>
    );
}
