import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Note, Badge } from "../../components/ui/ui";

import {
    useEffect,
    useState
} from "react";

import {
    getReportStatus,
    generateFinalReport,
    downloadFinalReport,
    downloadOutput
} from "../../services/api";


const files = [

    {
        name: "AI Canopy Prediction",
        file: "canopy_prediction_web.tif",
        type: "GeoTIFF",
        icon: "raster"
    },

    {
        name: "Ward Rankings GeoJSON",
        file: "ward_rankings_web.geojson",
        type: "GeoJSON",
        icon: "map"
    },

    {
        name: "Dashboard Data",
        file: "dashboard_data.json",
        type: "JSON",
        icon: "database"
    },

    {
        name: "Top Recommendations",
        file: "top10_recommendations.json",
        type: "JSON",
        icon: "file"
    },

    {
        name: "Final Recommendations",
        file: "final_recommendations.csv",
        type: "CSV",
        icon: "table"
    },

    {
        name: "Optimized Plantation Plan",
        file: "optimized_plan.csv",
        type: "CSV",
        icon: "table"
    },

    {
        name: "AI Evaluation Report",
        file: "CanopyAI_Evaluation_Report.pdf",
        type: "PDF",
        icon: "file"
    }

];


export default function Downloads() {

    // ======================================================
    // EXISTING DOWNLOAD STATE
    // ======================================================

    const [
        downloading,
        setDownloading
    ] = useState("");


    // ======================================================
    // FINAL REPORT STATE
    // ======================================================

    const [
        generatingReport,
        setGeneratingReport
    ] = useState(false);


    const [
        reportReady,
        setReportReady
    ] = useState(false);


    const [
        reportError,
        setReportError
    ] = useState("");


    // ======================================================
    // CHECK REPORT STATUS
    // ======================================================

    const checkReportStatus = async () => {

        try {

            const response =
                await getReportStatus();

            setReportReady(
                response.data?.ready === true
            );

        }

        catch (error) {

            console.error(
                "Report Status Error:",
                error
            );

        }

    };


    // ======================================================
    // CHECK WHEN PAGE LOADS
    // ======================================================

    useEffect(() => {

        checkReportStatus();

    }, []);


    // ======================================================
    // GENERATE FINAL REPORT
    // ======================================================

    const handleGenerateReport =
        async () => {

            try {

                setGeneratingReport(true);

                setReportError("");

                const response =
                    await generateFinalReport();


                if (
                    response.data?.success
                ) {

                    setReportReady(true);

                }

                else {

                    throw new Error(
                        response.data?.message ||
                        "Report generation failed."
                    );

                }

            }

            catch (error) {

                console.error(
                    "Report Generation Error:",
                    error
                );


                const message =
                    error.response?.data?.detail?.message ||
                    error.response?.data?.detail ||
                    error.message ||
                    "Unable to generate report.";


                setReportError(
                    message
                );

            }

            finally {

                setGeneratingReport(
                    false
                );

            }

        };


    // ======================================================
    // DOWNLOAD FINAL REPORT
    // ======================================================

    const handleDownloadReport =
        async () => {

            try {

                setReportError("");

                await downloadFinalReport();

            }

            catch (error) {

                console.error(
                    "Report Download Error:",
                    error
                );

                setReportError(
                    "Unable to download the final report."
                );

            }

        };


    // ======================================================
    // EXISTING FILE DOWNLOAD
    // ======================================================

    const downloadFile =
        async (file) => {

            try {

                setDownloading(file);


                const url = downloadOutput(file);


                const response =
                    await fetch(url);


                if (!response.ok) {

                    throw new Error(
                        "File not found"
                    );

                }


                const blob =
                    await response.blob();


                const link =
                    document.createElement(
                        "a"
                    );


                const objectUrl =
                    window.URL.createObjectURL(
                        blob
                    );


                link.href =
                    objectUrl;


                link.download =
                    file;


                document.body.appendChild(
                    link
                );


                link.click();


                link.remove();


                window.URL.revokeObjectURL(
                    objectUrl
                );

            }

            catch (error) {

                console.error(
                    "Download Error",
                    error
                );


                alert(
                    "File not available yet"
                );

            }

            finally {

                setDownloading("");

            }

        };


    return (
        <div className="page">
            <PageHead title="Downloads" meta={`${files.length + 1} files`} />

            <section className="report-cover">
                <span className="icon-tile lg"><Icon name="report" size={22} /></span>
                <div>
                    <span className="eyebrow">Decision report</span>
                    <h2>Final explainable AI report</h2>
                </div>
                {!reportReady ? (
                    <button className="btn btn-primary" onClick={handleGenerateReport} disabled={generatingReport}>
                        <Icon name={generatingReport ? "spinner" : "file"} size={16} />
                        {generatingReport ? "Generating" : "Generate report"}
                    </button>
                ) : (
                    <button className="btn btn-primary" onClick={handleDownloadReport}>
                        <Icon name="download" size={16} />
                        Download PDF
                    </button>
                )}
            </section>

            {reportError && <Note tone="crimson" icon="alert">{String(reportError)}</Note>}

            <Card title="Pipeline outputs" flush>
                <div className="row-list">
                    {files.map((item) => (
                        <div className="row-item" key={item.file}>
                            <span className="icon-tile"><Icon name={item.icon} size={18} /></span>
                            <div className="row-item-main">
                                <div className="row-item-title">{item.name}</div>
                                <div className="row-item-sub mono" title={item.file}>{item.file}</div>
                            </div>
                            <Badge tone="mist">{item.type}</Badge>
                            <button
                                className="btn btn-secondary btn-sm"
                                onClick={() => downloadFile(item.file)}
                                disabled={downloading === item.file}
                            >
                                <Icon name={downloading === item.file ? "spinner" : "download"} size={16} />
                                Download
                            </button>
                        </div>
                    ))}
                </div>
            </Card>
        </div>
    );
}
