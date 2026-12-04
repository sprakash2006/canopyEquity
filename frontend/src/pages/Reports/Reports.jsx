import { useEffect, useState } from "react";
import jsPDF from "jspdf";

import { getDashboard } from "../../services/api";
import Icon, { BrandMark } from "../../components/Icon/Icon";
import PlantationChart from "../../components/Charts/LineChart";
import LandCoverChart from "../../components/Charts/PieChart";
import { Card, Kpi, Loading, PRIORITIES } from "../../components/ui/ui";
import { CoolingCard, LandCard, ModelAccuracyCard, SensitivityCard, SpeciesCard } from "../../components/Insights/Insights";

const OUTPUTS = [
    "Canopy prediction (GeoTIFF)",
    "Impact score raster (GeoTIFF)",
    "Ward ranking (GeoJSON)",
    "Recommendations (CSV)",
    "Optimised plantation plan (CSV)",
];

export default function Reports() {
    const [summary, setSummary] = useState({});
    const [wards, setWards] = useState([]);
    const [loading, setLoading] = useState(true);

    useEffect(() => {
        async function loadReport() {
            try {
                const response = await getDashboard();
                setSummary(response.data.summary || {});
                setWards(response.data.dashboard || []);
            } catch (error) {
                console.error(error);
            } finally {
                setLoading(false);
            }
        }
        loadReport();
    }, []);

    const counts = Object.fromEntries(PRIORITIES.map((p) => [p.key, 0]));
    wards.forEach((w) => {
        const key = String(w.Priority || w.priority || "LOW").toUpperCase();
        if (counts[key] !== undefined) counts[key] += 1;
    });

    const downloadReport = () => {
        const doc = new jsPDF();
        // Cover band in midnight with snow text.
        doc.setFillColor(1, 7, 54);
        doc.rect(0, 0, 210, 42, "F");
        doc.setTextColor(255, 250, 250);
        doc.setFontSize(20);
        doc.text("CanopyAI evaluation report", 20, 22);
        doc.setFontSize(11);
        doc.text(`Generated ${new Date().toLocaleString("en-IN")}`, 20, 32);

        doc.setTextColor(0, 0, 0);
        doc.setFontSize(12);
        let y = 58;
        const details = [
            `Model: SegFormer-B0, Sentinel-2, 13 bands`,
            `Total wards: ${summary.total_wards || 0}`,
            `Top ward: ${summary.top_ward || "N/A"}`,
            `Highest score: ${Number(summary.highest_score || 0).toFixed(2)}`,
            `Average score: ${Number(summary.average_score || 0).toFixed(2)}`,
            `Priority mix: ${PRIORITIES.map((p) => `${p.label} ${counts[p.key]}`).join(", ")}`,
        ];
        details.forEach((line) => { doc.text(line, 20, y); y += 9; });

        y += 6;
        doc.setFontSize(13);
        doc.text("Generated outputs", 20, y);
        doc.setFontSize(12);
        y += 9;
        OUTPUTS.forEach((item) => { doc.text(`-  ${item}`, 24, y); y += 8; });

        doc.save("CanopyAI_Evaluation_Report.pdf");
    };

    return (
        <div className="page">
            <section className="report-cover">
                <BrandMark size={40} reversed />
                <div>
                    <span className="eyebrow">Evaluation report</span>
                    <h1>City analysis summary</h1>
                </div>
                <button className="btn btn-primary" onClick={downloadReport} disabled={loading}>
                    <Icon name="download" size={16} />
                    Export PDF
                </button>
            </section>

            {loading ? (
                <Loading label="Loading report" />
            ) : (
                <>
                    <section className="grid-4">
                        <Kpi label="Wards analysed" value={summary.total_wards || 0} />
                        <Kpi label="Top ward" value={summary.top_ward || "--"} tone="midnight" />
                        <Kpi label="Highest score" value={Number(summary.highest_score || 0).toFixed(2)} tone="crimson" />
                        <Kpi label="Average score" value={Number(summary.average_score || 0).toFixed(2)} tone="gold" />
                    </section>

                    <div className="grid-main">
                        <Card title="Top 10 wards by Priority score">
                            <PlantationChart dashboard={[...wards].sort((a, b) => Number(b.Composite_Score || 0) - Number(a.Composite_Score || 0))} summary={summary} />
                        </Card>
                        <Card title="Wards by priority">
                            <LandCoverChart dashboard={wards} />
                        </Card>
                    </div>

                    <div className="grid-main">
                        <ModelAccuracyCard />
                        <CoolingCard />
                    </div>

                    <LandCard />

                    <SensitivityCard />

                    <SpeciesCard />

                    <Card title="Generated outputs">
                        <div className="dl">
                            {OUTPUTS.map((item) => (
                                <div key={item}>
                                    <dt style={{ display: "flex", alignItems: "center", gap: 8, color: "#000" }}>
                                        <Icon name="check-circle" size={16} style={{ color: "#22396F" }} />
                                        {item}
                                    </dt>
                                </div>
                            ))}
                        </div>
                    </Card>
                </>
            )}
        </div>
    );
}
