import axios from "axios";

export const API_BASE_URL = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

// Optional key for the protected endpoints (/upload, /predict,
// /fetch-city-imagery, /report/generate). Needed only when the backend sets
// CANOPY_API_KEY. Note: Vite bakes VITE_* values into the JS bundle, so
// anyone who can load this frontend can read the key.
const API_KEY = import.meta.env.VITE_CANOPY_API_KEY;

const api = axios.create({

    baseURL: API_BASE_URL,

    timeout: 600000,

    headers: API_KEY ? { "X-API-Key": API_KEY } : {}

});


// ==========================================================
// HEALTH
// ==========================================================

export const getHealth = () =>

    api.get("/health");


// ==========================================================
// STATUS
// ==========================================================

export const getStatus = () =>

    api.get("/status");


// ==========================================================
// PIPELINE STATUS
// ==========================================================

export const getPipelineStatus = () =>

    api.get("/pipeline-status");


// ==========================================================
// DASHBOARD
// ==========================================================

export const getDashboard = () =>

    api.get("/dashboard");


// ==========================================================
// STATISTICS
// ==========================================================

export const getStatistics = () =>

    api.get("/statistics");


// ==========================================================
// RECOMMENDATIONS
// ==========================================================

export const getRecommendations = () =>

    api.get("/recommendations");


// ==========================================================
// WARD RANKINGS
// ==========================================================

export const getWardRankings = () =>

    api.get("/ward-rankings");

export const getRuns = () => api.get("/runs");


// ==========================================================
// UPLOAD IMAGE
// ==========================================================

export const uploadImage = (

    file,

    onUploadProgress

) => {

    const formData = new FormData();


    formData.append(

        "file",

        file

    );


    return api.post(

        "/upload",

        formData,

        {

            headers: {

                "Content-Type":

                    "multipart/form-data"

            },

            onUploadProgress

        }

    );

};


// ==========================================================
// FETCH A CITY FROM SATELLITE (issue #23)
// ==========================================================

// The backend allows up to CANOPY_FETCH_TIMEOUT_S (900 s by default) for a
// fetch, longer than the client's default 10-minute timeout.
const FETCH_CITY_TIMEOUT_MS = 16 * 60 * 1000;

export const fetchCityImagery = ({ wards, boundary = null, maxCloud = 30 }) =>

    api.post(

        "/fetch-city-imagery",

        { wards, boundary, max_cloud: maxCloud },

        { timeout: FETCH_CITY_TIMEOUT_MS }

    );


// ==========================================================
// RUN COMPLETE AI PIPELINE
// ==========================================================

export const runPrediction = () =>

    api.post("/predict");


// ==========================================================
// DOWNLOAD OUTPUT FILE
// ==========================================================

export const downloadOutput = (filename) => {

    return (

        `${API_BASE_URL}/outputs/${encodeURIComponent(filename)}`

    );

};


// ==========================================================
// FINAL AI EXPLAINABLE REPORT
// ==========================================================

export const getReportStatus = () => {

    return api.get(

        "/report/status"

    );

};


// ==========================================================
// GENERATE FINAL REPORT
// ==========================================================

export const generateFinalReport = () => {

    return api.post(

        "/report/generate"

    );

};


// ==========================================================
// DOWNLOAD FINAL REPORT
// ==========================================================

export const downloadFinalReport = async () => {

    const response = await api.get(

        "/report/download",

        {

            responseType: "blob"

        }

    );


    const blob = response.data;


    const url = window.URL.createObjectURL(

        blob

    );


    const link = document.createElement(

        "a"

    );


    link.href = url;


    link.download =

        "CanopyAI_Final_Report.pdf";


    document.body.appendChild(

        link

    );


    link.click();


    link.remove();


    window.URL.revokeObjectURL(

        url

    );


    return response;

};


// ==========================================================
// DEFAULT AXIOS INSTANCE
// ==========================================================

// ==========================================================
// IMPACT SCORE: HEXAGONS AND PIXELS
// ==========================================================

export const getImpactSources = () => api.get("/impact/sources");

export const getImpactHexagons = (source = "current") =>
    api.get("/impact/hexagons", { params: { source } });

export const getImpactPixels = (source, hex) =>
    api.get("/impact/pixels", { params: { source, hex } });


// ==========================================================
// BUDGET PLAN
// ==========================================================

export const getBudgetPlan = (totalBudget) =>
    api.post("/budget-plan", { total_budget: totalBudget });


// ==========================================================
// PLANNER (weights, water check, 0/1 knapsack)
// ==========================================================

export const getPlanDefaults = () => api.get("/plan/defaults");

export const getPlan = (body) => api.post("/plan", body);


// ==========================================================
// INSIGHTS: model accuracy, weight sensitivity, cooling fit,
// multi-year phased plan
// ==========================================================

export const getModelEvaluation = () => api.get("/model-evaluation");

export const getSensitivity = () => api.get("/sensitivity");

export const getCoolingModel = () => api.get("/cooling-model");

export const getPhasedPlanDefaults = () => api.get("/phased-plan/defaults");

export const getPhasedPlan = (body) => api.post("/phased-plan", body);

export const getLandSummary = () => api.get("/land-summary");

export const getSpeciesCatalogue = () => api.get("/species-catalogue");


export default api;
