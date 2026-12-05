import {
    ResponsiveContainer,
    BarChart,
    Bar,
    CartesianGrid,
    XAxis,
    YAxis,
    Tooltip,
    ReferenceLine,
    Cell,
} from "recharts";

import { AXIS_TICK, AXIS_LINE, GRID, CURSOR } from "./theme";
import { rampColor } from "./impactRamp";
import { priorityInfo } from "../ui/ui";

const short = (name) => (name.length > 18 ? `${name.slice(0, 17)}…` : name);

// Top-10 ward composite scores against the city average.
export default function PlantationChart({ dashboard = [], summary = {} }) {
    const data = dashboard.slice(0, 10).map((ward, index) => ({
        name: ward.ward_name || ward.Ward_Name || `Ward ${index + 1}`,
        score: Number(ward.Composite_Score ?? ward.score ?? ward.Impact_Mean ?? 0),
        priority: ward.Priority ?? ward.priority,
    }));

    const avg = summary.average_score != null ? Number(summary.average_score) : null;

    if (!data.length) return <div className="empty">No ward scores.</div>;

    const top = data.reduce((a, b) => (b.score > a.score ? b : a), data[0]);

    return (
        <>
            <div className="chart-box" style={{ height: Math.max(240, data.length * 30 + 40) }}>
                <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data} layout="vertical" margin={{ top: 4, right: 16, left: 4, bottom: 4 }} barCategoryGap={6}>
                        <CartesianGrid {...GRID} vertical horizontal={false} />
                        <XAxis type="number" tick={AXIS_TICK} axisLine={AXIS_LINE} tickLine={false} />
                        <YAxis
                            type="category"
                            dataKey="name"
                            width={140}
                            tick={AXIS_TICK}
                            tickFormatter={short}
                            axisLine={AXIS_LINE}
                            tickLine={false}
                            interval={0}
                        />
                        <Tooltip cursor={CURSOR} content={<ScoreTooltip />} isAnimationActive={false} />
                        {avg != null && Number.isFinite(avg) && (
                            <ReferenceLine x={avg} stroke="#383A3F" strokeOpacity={0.6} strokeDasharray="4 3" ifOverflow="extendDomain" />
                        )}
                        <Bar dataKey="score" radius={[0, 3, 3, 0]} isAnimationActive={false}>
                            {data.map((d) => <Cell key={d.name} fill={priorityInfo(d.priority)?.color || rampColor(d.score)} />)}
                        </Bar>
                    </BarChart>
                </ResponsiveContainer>
            </div>
            <p className="finding">
                Highest: <strong>{top.name}</strong> at {top.score.toFixed(2)}
                {avg != null && Number.isFinite(avg) && <> · city average {avg.toFixed(2)} (dashed)</>}
            </p>
        </>
    );
}

function ScoreTooltip({ active, payload, label }) {
    if (!active || !payload?.length) return null;
    return (
        <div className="chart-tooltip">
            <span>{label}</span>
            <strong>{Number(payload[0].value).toFixed(2)}</strong>
        </div>
    );
}
