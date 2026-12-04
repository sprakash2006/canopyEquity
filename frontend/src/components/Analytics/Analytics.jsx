import PlantationChart from "../Charts/LineChart";
import LandCoverChart from "../Charts/PieChart";
import { Card } from "../ui/ui";

export default function Analytics({ dashboard = [], summary = {} }) {
    return (
        <div className="grid-main">
            <Card title="Top 10 wards by composite score">
                <PlantationChart dashboard={dashboard} summary={summary} />
            </Card>
            <Card title="Wards by priority">
                <LandCoverChart dashboard={dashboard} summary={summary} />
            </Card>
        </div>
    );
}
