// Client-side checks for "Fetch a city" (issue #23), so a ward file missing
// Census fields fails in the browser instead of after a slow upload.
// Field names mirror REQUIRED_FIELDS in backend/imagery_fetcher/vulnerability.py;
// the backend still does the full validation.

export const REQUIRED_WARD_FIELDS = [
    { label: "total population", names: ["total_population", "population"] },
    { label: "slum households", names: ["slum_households", "jj_households", "jhuggi_jhopri_households"] },
    { label: "literate population", names: ["literate_population", "literate"] },
    { label: "total households", names: ["total_households", "households"] },
    { label: "piped-water households", names: ["households_piped_water_premises", "piped_water_households"] },
];

const isNumber = (value) => value !== null && value !== "" && Number.isFinite(Number(value));

export function checkWards(geojson) {
    if (!geojson || geojson.type !== "FeatureCollection" || !Array.isArray(geojson.features)) {
        return { ok: false, error: "The ward file must be a GeoJSON FeatureCollection." };
    }
    const features = geojson.features;
    if (features.length === 0) {
        return { ok: false, error: "The ward file has no features." };
    }
    const noGeometry = features.filter((f) => !f?.geometry).length;
    if (noGeometry) {
        return { ok: false, error: `${noGeometry} ward(s) have no geometry.` };
    }

    const problems = [];
    for (const field of REQUIRED_WARD_FIELDS) {
        // The backend uses the first accepted name that exists as a column.
        const name = field.names.find((n) => features.some((f) => f.properties && n in f.properties));
        if (!name) {
            problems.push(`missing "${field.label}" (accepted names: ${field.names.join(", ")})`);
            continue;
        }
        const bad = features.filter((f) => !isNumber(f.properties?.[name])).length;
        if (bad) {
            problems.push(`"${name}" is empty or not a number in ${bad} of ${features.length} wards`);
        }
    }
    if (problems.length) {
        return { ok: false, error: `Census data incomplete: ${problems.join("; ")}.` };
    }
    return { ok: true, wardCount: features.length };
}

export async function readGeoJson(file) {
    try {
        return JSON.parse(await file.text());
    } catch {
        throw new Error(`${file.name} is not valid JSON.`);
    }
}
