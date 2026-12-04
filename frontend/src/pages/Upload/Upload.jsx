import { useState } from "react";
import { useNavigate } from "react-router-dom";

import Icon from "../../components/Icon/Icon";
import { PageHead, Card, Note } from "../../components/ui/ui";

import {
    uploadImage,
    fetchCityImagery,
    runPrediction,
    getPipelineStatus
} from "../../services/api";

import { checkWards, readGeoJson } from "./cityInputs";

const PIPELINE_STEPS = 6;

export default function Upload() {

    const navigate = useNavigate();

    // "upload" = send a GeoTIFF; "city" = fetch imagery for a city (#23).
    const [mode, setMode] = useState("upload");

    const [file, setFile] = useState(null);

    const [wardFile, setWardFile] = useState(null);
    const [boundaryFile, setBoundaryFile] = useState(null);
    const [maxCloud, setMaxCloud] = useState(30);
    const [wardCheck, setWardCheck] = useState(null);
    const [fetchResult, setFetchResult] = useState(null);

    const [busy, setBusy] = useState(false);
    const [progress, setProgress] = useState(0);
    const [message, setMessage] = useState("");
    const [isError, setIsError] = useState(false);

    const report = (text, error = false) => {
        setMessage(text);
        setIsError(error);
    };

    const switchMode = (next) => {
        if (busy) return;
        setMode(next);
        report("");
        setProgress(0);
        setFetchResult(null);
    };

    // ======================================================
    // FILE SELECT
    // ======================================================

    const handleFileChange = (event) => {
        if (event.target.files.length > 0) {
            setFile(event.target.files[0]);
            report("");
            setProgress(0);
        }
    };

    const handleWardFile = async (event) => {
        const selected = event.target.files[0] || null;
        setWardFile(selected);
        setFetchResult(null);
        report("");
        if (!selected) {
            setWardCheck(null);
            return;
        }
        try {
            setWardCheck(checkWards(await readGeoJson(selected)));
        } catch (error) {
            setWardCheck({ ok: false, error: error.message });
        }
    };

    // ======================================================
    // RUN PIPELINE + POLL (shared by both modes)
    // ======================================================

    const runPipeline = async () => {

        setProgress(0);
        report("Running AI Engine...");

        await runPrediction();

        report("Analysis is running. This can take several minutes for large imagery...");

        await new Promise((resolve, reject) => {
            const timer = setInterval(async () => {
                try {
                    const response = await getPipelineStatus();
                    const steps = Object.values(response.data?.pipeline || {}).filter((step) => step?.status);
                    const failed = steps.find((step) => step.status === "failed");
                    const completed = steps.filter((step) => step.status === "completed").length;
                    setProgress(Math.round((completed / PIPELINE_STEPS) * 100));
                    if (failed) {
                        clearInterval(timer);
                        reject(new Error(failed.error || "Pipeline failed."));
                    } else if (completed === PIPELINE_STEPS) {
                        clearInterval(timer);
                        resolve();
                    }
                } catch (pollError) {
                    clearInterval(timer);
                    reject(pollError);
                }
            }, 2000);
        });

        setProgress(100);
        report("Analysis completed successfully.");

        localStorage.setItem("dashboardRefresh", Date.now().toString());

        setTimeout(() => navigate("/", { replace: true }), 1200);
    };

    const fail = (error) => {
        console.error(error);
        const detail = error.response?.data?.detail;
        report(
            (typeof detail === "string" ? detail : null) || error.message || "Analysis failed.",
            true
        );
        setProgress(0);
    };

    // ======================================================
    // MODE 1: UPLOAD + RUN AI
    // ======================================================

    const handleAnalyze = async () => {

        if (!file) {
            report("Please select a GeoTIFF (.tif/.tiff) file.", true);
            return;
        }

        try {
            setBusy(true);
            setProgress(0);
            report("Uploading satellite image...");

            await uploadImage(file, (event) => {
                if (!event.total) return;
                setProgress(Math.round((event.loaded * 100) / event.total));
            });

            setProgress(100);
            report("Upload completed.");
            await new Promise((resolve) => setTimeout(resolve, 500));

            await runPipeline();
        }
        catch (error) {
            fail(error);
        }
        finally {
            setBusy(false);
        }
    };

    // ======================================================
    // MODE 2: FETCH CITY + RUN AI (issue #23)
    // ======================================================

    const handleFetchCity = async () => {

        if (!wardFile || !wardCheck?.ok) {
            report(wardCheck?.error || "Please select a Census-enriched ward GeoJSON file.", true);
            return;
        }

        try {
            setBusy(true);
            setFetchResult(null);
            setProgress(0);
            report("Reading files...");

            const wards = await readGeoJson(wardFile);
            const boundary = boundaryFile ? await readGeoJson(boundaryFile) : null;

            report("Fetching Sentinel-2, Landsat and WorldCover for the city. This can take several minutes...");

            const response = await fetchCityImagery({ wards, boundary, maxCloud: Number(maxCloud) });
            setFetchResult(response.data);

            await runPipeline();
        }
        catch (error) {
            fail(error);
        }
        finally {
            setBusy(false);
        }
    };

    const scene = fetchResult && (
        <div className="form-stack">
            <dl className="dl">
                <div><dt>Scene date</dt><dd>{String(fetchResult.scene_date || "").slice(0, 10) || "--"}</dd></div>
                <div><dt>Tiles</dt><dd>{fetchResult.scene_ids?.length ?? 1}</dd></div>
                <div><dt>Polygon covered</dt><dd>{fetchResult.coverage != null ? `${Math.round(fetchResult.coverage * 100)}%` : "--"}</dd></div>
                <div><dt>Cloud over city</dt><dd>{fetchResult.aoi_cloud_pct != null ? `${fetchResult.aoi_cloud_pct}%` : "--"}</dd></div>
            </dl>
            {fetchResult.warnings?.length > 0 && (
                <Note tone="gold" icon="alert">
                    <ul>
                        {fetchResult.warnings.map((warning) => <li key={warning}>{warning}</li>)}
                    </ul>
                </Note>
            )}
        </div>
    );

    const FileField = ({ label, optional, accept, file: chosen, onChange, icon }) => (
        <label className="field">
            <span className="field-label">{label}{optional && <span className="faint"> · optional</span>}</span>
            <span className="file-drop">
                <span className="icon-tile"><Icon name={icon} size={18} /></span>
                <span className="file-drop-text">
                    <span className="file-drop-name truncate" style={{ display: "block" }} title={chosen?.name}>
                        {chosen ? chosen.name : "Choose file"}
                    </span>
                    <span className="file-drop-hint">{accept.split(",").join(" / ")}</span>
                </span>
                <input type="file" accept={accept} onChange={onChange} disabled={busy} />
            </span>
        </label>
    );

    return (

        <div className="page">

            <PageHead title="New analysis">
                <div className="seg" role="tablist">
                    <button role="tab" aria-selected={mode === "upload"} className={mode === "upload" ? "active" : ""}
                            disabled={busy} onClick={() => switchMode("upload")}>
                        <Icon name="upload" size={16} />
                        Upload GeoTIFF
                    </button>
                    <button role="tab" aria-selected={mode === "city"} className={mode === "city" ? "active" : ""}
                            disabled={busy} onClick={() => switchMode("city")}>
                        <Icon name="satellite" size={16} />
                        Fetch a city
                    </button>
                </div>
            </PageHead>

            <div className="upload-layout">

                {mode === "upload" ? (
                    <Card title="Sentinel-2 GeoTIFF" sub="13 bands: B01–B09, B8A, B11, B12, SCL">
                        <div className="form-stack">
                            <FileField label="Satellite image" accept=".tif,.tiff" file={file} onChange={handleFileChange} icon="raster" />

                            <div className="form-actions">
                                <button className="btn btn-primary" disabled={busy} onClick={handleAnalyze}>
                                    {busy
                                        ? <><Icon name="spinner" size={16} /> Processing</>
                                        : <><Icon name="play" size={16} /> Run analysis</>}
                                </button>
                            </div>
                        </div>
                    </Card>
                ) : (
                    <Card title="City imagery" sub="Sentinel-2, Landsat heat and WorldCover for the ward polygons">
                        <div className="form-stack">
                            <FileField label="Ward GeoJSON with Census fields" accept=".geojson,.json" file={wardFile} onChange={handleWardFile} icon="map" />

                            {wardCheck && (
                                <p className={`field-status ${wardCheck.ok ? "ok" : "bad"}`}>
                                    <Icon name={wardCheck.ok ? "check-circle" : "x-circle"} size={15} />
                                    <span>{wardCheck.ok ? `${wardCheck.wardCount} wards with Census data` : wardCheck.error}</span>
                                </p>
                            )}

                            <FileField label="City boundary GeoJSON" optional accept=".geojson,.json" file={boundaryFile}
                                       onChange={(event) => setBoundaryFile(event.target.files[0] || null)} icon="pin" />

                            <label className="field">
                                <span className="field-label">Max scene cloud cover (%)</span>
                                <input className="input w-sm" type="number" min="1" max="100" value={maxCloud} disabled={busy}
                                       onChange={(event) => setMaxCloud(event.target.value)} />
                            </label>

                            <div className="form-actions">
                                <button className="btn btn-primary" disabled={busy || !wardCheck?.ok} onClick={handleFetchCity}>
                                    {busy
                                        ? <><Icon name="spinner" size={16} /> Processing</>
                                        : <><Icon name="satellite" size={16} /> Fetch and run</>}
                                </button>
                            </div>

                            {scene}
                        </div>
                    </Card>
                )}

                <Card title="Status">
                    <div className="form-stack">
                        {busy ? (
                            <div className="run-progress">
                                <div className="progress" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
                                    <span style={{ width: `${progress}%` }} />
                                </div>
                                <div className="run-progress-meta"><span>Progress</span><span className="mono">{progress}%</span></div>
                            </div>
                        ) : !message && (
                            <p className="muted">Idle</p>
                        )}

                        {message && (
                            <Note tone={isError ? "crimson" : "navy"} icon={isError ? "alert" : busy ? "spinner" : "check-circle"}>
                                {message}
                            </Note>
                        )}
                    </div>
                </Card>

            </div>

        </div>

    );

}
