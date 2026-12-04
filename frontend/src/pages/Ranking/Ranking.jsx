import { useEffect, useMemo, useState } from "react";

import { getWardRankings } from "../../services/api";
import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Loading, Empty, PriorityBadge } from "../../components/ui/ui";

const rankOf = (w) => Number(w.Final_Rank ?? w.final_rank ?? w.Rank ?? w.rank ?? 999);
const nameOf = (w) => w.ward_name ?? w.WARD_NAME ?? w.name ?? w.Name ?? "Unknown ward";
const scoreOf = (w) => Number(w.Composite_Score ?? w.Final_Score ?? w.final_score ?? w.score ?? 0);

export default function Ranking() {
    const [wards, setWards] = useState([]);
    const [loading, setLoading] = useState(true);
    const [query, setQuery] = useState("");

    useEffect(() => {
        async function loadRanking() {
            try {
                const response = await getWardRankings();
                let data = response.data;
                if (data.type === "FeatureCollection" && Array.isArray(data.features)) {
                    data = data.features.map((feature) => feature.properties);
                } else if (data.data && data.data.type === "FeatureCollection") {
                    data = data.data.features.map((feature) => feature.properties);
                } else if (Array.isArray(data)) {
                    // already an array
                } else if (Array.isArray(data.rankings)) {
                    data = data.rankings;
                } else if (Array.isArray(data.ward_rankings)) {
                    data = data.ward_rankings;
                } else {
                    data = [];
                }
                setWards(data);
            } catch (error) {
                console.error("Ranking Error", error);
                setWards([]);
            } finally {
                setLoading(false);
            }
        }
        loadRanking();
    }, []);

    const rows = useMemo(() => {
        const sorted = [...wards].sort((a, b) => rankOf(a) - rankOf(b));
        const q = query.trim().toLowerCase();
        return q ? sorted.filter((w) => String(nameOf(w)).toLowerCase().includes(q)) : sorted;
    }, [wards, query]);

    return (
        <div className="page">
            <PageHead title="Ward ranking" meta={loading ? undefined : `${wards.length} wards`}>
                <label className="search-field">
                    <Icon name="search" size={16} />
                    <input className="input" placeholder="Filter wards" value={query} onChange={(e) => setQuery(e.target.value)} aria-label="Filter wards" />
                </label>
            </PageHead>

            <Card flush>
                {loading ? (
                    <div style={{ padding: 24 }}><Loading label="Loading rankings" /></div>
                ) : rows.length === 0 ? (
                    <Empty>No wards.</Empty>
                ) : (
                    <div className="table-wrap" style={{ maxHeight: "calc(100vh - 230px)" }}>
                        <table className="tbl">
                            <thead>
                                <tr><th>Rank</th><th>Ward</th><th className="num">Composite score</th><th>Priority</th></tr>
                            </thead>
                            <tbody>
                                {rows.map((ward, index) => {
                                    const name = nameOf(ward);
                                    return (
                                        <tr key={`${name}-${index}`}>
                                            <td className="rank">{ward.Final_Rank ?? ward.final_rank ?? ward.Rank ?? ward.rank ?? index + 1}</td>
                                            <td className="cell-ellipsis" title={name}>{name}</td>
                                            <td className="num">{scoreOf(ward).toFixed(2)}</td>
                                            <td><PriorityBadge value={ward.Priority ?? ward.priority} /></td>
                                        </tr>
                                    );
                                })}
                            </tbody>
                        </table>
                    </div>
                )}
            </Card>
        </div>
    );
}
