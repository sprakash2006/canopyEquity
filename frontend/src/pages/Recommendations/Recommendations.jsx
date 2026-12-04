import { useEffect, useState } from "react";

import { Link } from "react-router-dom";

import { getRecommendations } from "../../services/api";
import Icon from "../../components/Icon/Icon";
import { PageHead, Loading, Empty, PriorityBadge, fmt } from "../../components/ui/ui";

function RecCard({ item, index }) {
    const name = item.ward_name || `Ward ${index + 1}`;
    return (
        <article className="card rec-card">
            <div className="rec-head">
                <span className="icon-tile"><Icon name="tree" size={18} /></span>
                <div>
                    <span className="rec-rank">#{String(index + 1).padStart(2, "0")}</span>
                    <div className="rec-name" title={name}>{name}</div>
                </div>
                <PriorityBadge value={item.Priority} />
            </div>

            <div className="rec-stats">
                <div className="rec-stat">
                    <span className="eyebrow">Trees</span>
                    <strong>{fmt(item.Recommended_Trees)}</strong>
                </div>
                <div className="rec-stat">
                    <span className="eyebrow">Budget</span>
                    <strong title={item.Estimated_Budget != null ? `₹${fmt(item.Estimated_Budget)}` : undefined}>
                        {item.Estimated_Budget != null ? `₹${fmt(item.Estimated_Budget)}` : "--"}
                    </strong>
                </div>
                <div className="rec-stat">
                    <span className="eyebrow">Cooling</span>
                    <strong>{fmt(item.Estimated_Cooling_C, 2)}</strong>
                    <small>°C</small>
                </div>
                <div className="rec-stat">
                    <span className="eyebrow">Carbon</span>
                    <strong>{fmt(item.Annual_CO2_Tons, 1)}</strong>
                    <small>t CO₂/yr at maturity</small>
                </div>
            </div>

            <p className="rec-text">
                Impact score <strong>{Number(item.Final_Score ?? item.Composite_Score ?? 0).toFixed(2)}</strong>
                {item.Recommended_Species && <> · Species <strong>{item.Recommended_Species}</strong></>}
            </p>
            {item.Why_This_Ward && <p className="rec-text">{item.Why_This_Ward}</p>}
        </article>
    );
}

export default function Recommendations() {
    const [recommendations, setRecommendations] = useState([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        async function loadRecommendations() {
            try {
                const response = await getRecommendations();
                setRecommendations(response.data.recommendations || []);
            } catch (error) {
                console.error("Recommendation Error", error);
                setRecommendations([]);
            } finally {
                setLoading(false);
            }
        }
        loadRecommendations();
    }, []);

    return (
        <div className="page">
            <PageHead title="Recommendations" meta={loading ? undefined : `Top ${Math.min(10, recommendations.length)} of ${recommendations.length} wards`}>
                <Link to="/planner" className="btn btn-secondary btn-sm">
                    <Icon name="sliders" size={16} />
                    Plan budget
                </Link>
            </PageHead>
            {loading ? (
                <Loading label="Loading recommendations" />
            ) : recommendations.length === 0 ? (
                <Empty>No recommendations.</Empty>
            ) : (
                <div className="rec-grid">
                    {recommendations.slice(0, 10).map((item, index) => (
                        <RecCard key={`${item.ward_name}-${index}`} item={item} index={index} />
                    ))}
                </div>
            )}
        </div>
    );
}
