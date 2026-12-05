import { useEffect, useState } from "react";

import {
    getCoolingModel, getLandSummary, getModelEvaluation, getPhasedPlan, getPhasedPlanDefaults, getSensitivity,
    getSpeciesCatalogue,
} from "../../services/api";
import Icon from "../Icon/Icon";
import { Card, Empty, Kpi, Loading, Note, fmt } from "../ui/ui";

// Loads one insights JSON; null while loading, {available:false} when missing.
function useInsight(load) {
    const [data, setData] = useState(null);
    useEffect(() => {
        let live = true;
        load().then((r) => live && setData(r.data)).catch(() => live && setData({ available: false }));
        return () => { live = false; };
    }, [load]);
    return data;
}

const pct = (v, digits = 1) => (v == null ? "--" : `${(Number(v) * 100).toFixed(digits)}%`);

// ---- #4 model accuracy ----------------------------------------------------------

export function ModelAccuracyCard() {
    const data = useInsight(getModelEvaluation);
    if (!data) return <Card title="Land-cover model accuracy"><Loading /></Card>;
    if (!data.available) {
        return (
            <Card title="Land-cover model accuracy">
                <Empty>Run <code>scripts/train_spatial.py</code> and <code>scripts/write_model_evaluation.py</code> to measure the model.</Empty>
            </Card>
        );
    }
    // Spatial-split file: test / baseline_test / random_split_model_on_test.
    // Older file: validation / holdout.
    const cols = data.test
        ? [["Held-out test blocks", data.test, true],
           data.baseline_test && ["Same split, original recipe", data.baseline_test],
           data.improved_test && ["Same split, tree-weighted recipe", data.improved_test],
           data.random_split_model_on_test && ["Deployed model (saw these pixels)", data.random_split_model_on_test]]
        : [["Holdout pixels only", data.holdout, true], ["All validation pixels", data.validation]];
    const shown = cols.filter((c) => c && c[1]);
    const rows = [
        ["Pixel accuracy", (m) => m.pixel_accuracy],
        ["Macro F1", (m) => m.macro_f1],
        ["Mean IoU", (m) => m.mean_iou],
        ...data.classes.map((c) => [`IoU: ${c}`, (m) => m.per_class_iou?.[c]]),
    ];
    const split = data.split;
    return (
        <Card title="Land-cover model accuracy" sub={data.model}>
            <div className="table-wrap">
                <table className="tbl">
                    <thead>
                        <tr>
                            <th>Metric</th>
                            {shown.map(([label]) => <th key={label} className="num">{label}</th>)}
                        </tr>
                    </thead>
                    <tbody>
                        {rows.map(([label, get]) => (
                            <tr key={label}>
                                <td>{label}</td>
                                {shown.map(([col, m, main]) => (
                                    <td key={col} className="num">{main ? <strong>{pct(get(m))}</strong> : pct(get(m))}</td>
                                ))}
                            </tr>
                        ))}
                        <tr>
                            <td>Pixels tested</td>
                            {shown.map(([col, m]) => <td key={col} className="num">{fmt(m.pixels)}</td>)}
                        </tr>
                    </tbody>
                </table>
            </div>
            <div style={{ marginTop: 12 }}>
                <Note tone="gold" icon="info">
                    {split ? (
                        <><strong>The first column is the expected accuracy on new areas.</strong> The same recipe was
                        retrained with the scene cut into {Math.round(split.block_km)} km blocks: whole blocks for
                        training ({split.train_tiles} tiles), choosing the checkpoint ({split.val_tiles}) and testing
                        ({split.test_tiles}), so no test pixel was seen in training.</>
                    ) : (
                        <><strong>Use the holdout column.</strong> It counts only validation pixels that no training
                        tile covers. {pct(data.train_overlap_share, 0)} of validation pixels were also seen in training.</>
                    )}
                    <ul style={{ margin: "6px 0 0", paddingLeft: 18 }}>
                        {(data.caveats || []).map((c) => <li key={c}>{c}</li>)}
                    </ul>
                </Note>
            </div>
        </Card>
    );
}

// ---- #5 weight sensitivity -----------------------------------------------------------

const FACTOR_LABEL = { heat: "Heat", canopy: "Canopy deficit", vulnerability: "Vulnerability", vegetation: "Vegetation deficit" };

export function SensitivityCard() {
    const data = useInsight(getSensitivity);
    if (!data) return <Card title="Ranking sensitivity to weights"><Loading /></Card>;
    if (!data.available) {
        return <Card title="Ranking sensitivity to weights"><Empty>Run the pipeline to test the weights.</Empty></Card>;
    }
    const s = data.summary;
    return (
        <Card title="Ranking sensitivity to weights" sub={`Each weight moved ±10%, others rescaled; top ${data.k} of ${data.wards} wards compared`}>
            <section className="grid-3" style={{ marginBottom: 12 }}>
                <Kpi label={`Top ${data.k} kept (worst)`} value={`${s.min_top_k_kept_pct}%`} hint={s.most_sensitive} tone="crimson" />
                <Kpi label={`Top ${data.k} kept (mean)`} value={`${s.mean_top_k_kept_pct}%`} />
                <Kpi label="Rank correlation (min)" value={Number(s.min_rank_correlation).toFixed(3)} hint="Spearman, all wards" tone="gold" />
            </section>
            <div className="table-wrap">
                <table className="tbl">
                    <thead>
                        <tr>
                            <th>Weight</th><th className="num">Change</th><th className="num">Top {data.k} kept</th>
                            <th className="num">Rank corr.</th><th className="num">Max shift</th><th>Entered top {data.k}</th>
                        </tr>
                    </thead>
                    <tbody>
                        {data.scenarios.map((x) => (
                            <tr key={`${x.factor}${x.change_pct}`}>
                                <td>{FACTOR_LABEL[x.factor] || x.factor}</td>
                                <td className="num">{x.change_pct > 0 ? "+" : ""}{x.change_pct}%</td>
                                <td className="num">{x.top_k_kept} ({x.top_k_kept_pct}%)</td>
                                <td className="num">{Number(x.rank_correlation).toFixed(3)}</td>
                                <td className="num">{x.max_rank_shift_in_top_k}</td>
                                <td className="cell-ellipsis" title={x.entered_top_k.join(", ")}>{x.entered_top_k.join(", ") || "--"}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
        </Card>
    );
}

// ---- #7 cooling fit --------------------------------------------------------------------

export function CoolingCard() {
    const data = useInsight(getCoolingModel);
    if (!data) return <Card title="Cooling estimate"><Loading /></Card>;
    if (!data.available) return <Card title="Cooling estimate"><Empty>Run the pipeline to fit the cooling model.</Empty></Card>;
    const fitted = data.method === "fitted";
    return (
        <Card title="Cooling estimate" sub={fitted ? "Fitted on this run's wards: mean land surface temperature vs canopy share" : "Fixed rate (fit not usable)"}>
            <dl className="dl">
                {fitted ? (
                    <>
                        <div><dt>Cooling per +10% canopy</dt><dd>{(-data.slope_c_per_canopy_share * 0.1).toFixed(2)} °C</dd></div>
                        <div><dt>Fit r²</dt><dd>{Number(data.r2).toFixed(3)}</dd></div>
                        <div><dt>Wards in the fit</dt><dd>{fmt(data.n)}</dd></div>
                        <div><dt>Canopy share range</dt><dd>{pct(data.canopy_share_range?.[0], 0)} – {pct(data.canopy_share_range?.[1], 0)}</dd></div>
                        <div><dt>Crown area per tree</dt><dd>{data.crown_area_m2_per_tree} m²</dd></div>
                    </>
                ) : (
                    <>
                        <div><dt>Reason</dt><dd title={data.reason}>{data.reason}</dd></div>
                        <div><dt>Rate used</dt><dd>{data.rate_c_per_1000_trees} °C per 1,000 trees</dd></div>
                    </>
                )}
            </dl>
            {fitted && data.r2 < 0.2 && (
                <div style={{ marginTop: 12 }}>
                    <Note tone="gold">Low r²: canopy explains little of the temperature difference between wards, so treat cooling figures as rough.</Note>
                </div>
            )}
        </Card>
    );
}

// ---- #9 phased plan ----------------------------------------------------------------------

export function PhasedPlanCard({ initialBudget = 50000000 }) {
    const [form, setForm] = useState({ annual_budget: initialBudget, years: 5, survival_rate: 0.8, maintenance_cost_per_tree_per_year: 60, maintenance_years: 3 });
    const [plan, setPlan] = useState(null);
    const [error, setError] = useState("");
    const [busy, setBusy] = useState(false);

    useEffect(() => {
        getPhasedPlanDefaults().then((r) => setForm((f) => ({ ...f, ...r.data }))).catch(() => {});
    }, []);

    const set = (key) => (e) => setForm((f) => ({ ...f, [key]: e.target.value }));

    const run = async () => {
        setBusy(true);
        setError("");
        try {
            const body = Object.fromEntries(Object.entries(form).map(([k, v]) => [k, Number(v)]));
            const r = await getPhasedPlan(body);
            setPlan(r.data);
        } catch (e) {
            const detail = e.response?.data?.detail;
            setError(typeof detail === "string" ? detail : "Could not build the phased plan. Check the inputs.");
        } finally {
            setBusy(false);
        }
    };

    useEffect(() => { run(); }, []); // eslint-disable-line react-hooks/exhaustive-deps

    const t = plan?.totals;
    return (
        <Card title="Multi-year phased plan" sub="Each year pays care for surviving young trees first, then plants wards in priority-score order">
            <div className="phase-form">
                <label className="field">
                    <span className="field-label">Budget per year (₹)</span>
                    <input className="input" type="number" min="1" step="any" value={form.annual_budget} onChange={set("annual_budget")} />
                </label>
                <label className="field">
                    <span className="field-label">Years</span>
                    <input className="input" type="number" min="1" max="20" value={form.years} onChange={set("years")} />
                </label>
                <label className="field">
                    <span className="field-label">Sapling survival</span>
                    <input className="input" type="number" min="0.05" max="1" step="0.05" value={form.survival_rate} onChange={set("survival_rate")} />
                </label>
                <label className="field">
                    <span className="field-label">Care ₹/tree/year</span>
                    <input className="input" type="number" min="0" step="any" value={form.maintenance_cost_per_tree_per_year} onChange={set("maintenance_cost_per_tree_per_year")} />
                </label>
                <label className="field">
                    <span className="field-label">Care years</span>
                    <input className="input" type="number" min="0" max="20" value={form.maintenance_years} onChange={set("maintenance_years")} />
                </label>
                <button className="btn btn-primary btn-sm" onClick={run} disabled={busy}>
                    <Icon name={busy ? "spinner" : "check-circle"} size={16} />Build plan
                </button>
            </div>

            {error && <Note tone="crimson" icon="alert">{error}</Note>}

            {t && (
                <>
                    <section className="grid-4" style={{ margin: "12px 0" }}>
                        <Kpi label="Trees planted" value={fmt(t.trees_planted)} hint={`${fmt(t.trees_surviving)} survive`} tone="midnight" />
                        <Kpi label="Wards completed" value={`${fmt(t.wards_completed)} / ${fmt(t.wards_total)}`} hint={`${fmt(t.wards_started)} started`} />
                        <Kpi label="Planting + care" value={`₹${fmt(t.planting_cost + t.maintenance_cost)}`} hint={`care ₹${fmt(t.maintenance_cost)}`} tone="gold" />
                        <Kpi label="CO₂ at maturity" value={`${fmt(t.co2_tons_per_year_at_maturity, 1)} t/yr`} hint="surviving trees" />
                    </section>
                    <div className="table-wrap">
                        <table className="tbl">
                            <thead>
                                <tr>
                                    <th>Year</th><th className="num">Planted</th><th className="num">Survive</th>
                                    <th className="num">In care</th><th className="num">Planting (₹)</th><th className="num">Care (₹)</th>
                                    <th className="num">Unspent (₹)</th><th className="num">Wards done</th><th className="num">Total surviving</th>
                                </tr>
                            </thead>
                            <tbody>
                                {plan.schedule.map((y) => (
                                    <tr key={y.year}>
                                        <td className="rank">{y.year}</td>
                                        <td className="num">{fmt(y.trees_planted)}</td>
                                        <td className="num">{fmt(y.trees_surviving)}</td>
                                        <td className="num">{fmt(y.trees_in_care)}</td>
                                        <td className="num">{fmt(y.planting_cost)}</td>
                                        <td className="num">{fmt(y.maintenance_cost)}</td>
                                        <td className="num">{fmt(y.unspent)}</td>
                                        <td className="num" title={y.wards_completed.join(", ")}>{fmt(y.wards_completed.length)}</td>
                                        <td className="num"><strong>{fmt(y.cumulative_surviving_trees)}</strong></td>
                                    </tr>
                                ))}
                            </tbody>
                        </table>
                    </div>
                    <p className="faint" style={{ fontSize: 12, margin: "8px 0 0" }}>
                        Dead saplings are not replanted. Care is paid for {plan.assumptions.maintenance_years} years after planting.
                    </p>
                </>
            )}
        </Card>
    );
}

// ---- #5, #6, #8 land, street trees and absolute need ---------------------------

export function LandCard() {
    const data = useInsight(getLandSummary);
    if (!data) return <Card title="Plantable land and street trees"><Loading /></Card>;
    if (!data.available) return <Card title="Plantable land and street trees"><Empty>Run the pipeline first.</Empty></Card>;
    const removed = data.plantable_raw_km2 != null && data.plantable_km2 != null ? data.plantable_raw_km2 - data.plantable_km2 : null;
    return (
        <Card title="Plantable land and street trees" sub="Open land from the land-cover model, minus OpenStreetMap roads, airports, railways, water and other land that cannot take trees">
            <section className="grid-4" style={{ marginBottom: 12 }}>
                <Kpi label="Plantable land" value={data.plantable_km2 == null ? "--" : `${fmt(data.plantable_km2, 1)} km²`}
                    hint={removed == null ? undefined : `${fmt(removed, 1)} km² removed`} tone="midnight" />
                <Kpi label="Of which public" value={data.plantable_public_km2 == null ? "--" : `${fmt(data.plantable_public_km2, 1)} km²`}
                    hint="parks, forests, campuses" />
                <Kpi label="Street trees" value={fmt(data.street_trees)}
                    hint={data.wards_with_street_trees == null ? undefined : `${fmt(data.wards_with_street_trees)} wards · ${fmt(data.street_verge_km)} km verge`} tone="gold" />
                <Kpi label="Absolute need" value={data.absolute_need_mean == null ? "--" : `${fmt(data.absolute_need_mean, 1)} / 100`}
                    hint="city mean, fixed scale" tone="crimson" />
            </section>
            <p className="faint" style={{ fontSize: 12, margin: 0 }}>
                Absolute need uses fixed ranges (surface temperature 30–50 °C, NDVI 0.6–0, canopy share), so it can be compared
                between runs and cities; the Priority score is relative to each run.
                {data.wards_without_trees ? ` ${fmt(data.wards_without_trees)} wards still have no space for trees.` : ""}
            </p>
        </Card>
    );
}

// ---- #7 species catalogue ---------------------------------------------------------------

const LEVEL = { 1: "Low", 2: "Medium", 3: "High" };

export function SpeciesCard() {
    const data = useInsight(getSpeciesCatalogue);
    if (!data) return <Card title="Native species"><Loading /></Card>;
    return (
        <Card title="Native species" sub="Each ward gets a mix for open land and, if it has street trees, for streets">
            <div className="table-wrap">
                <table className="tbl">
                    <thead>
                        <tr><th>Species</th><th>Botanical name</th><th>Water need</th><th>Heat tolerance</th><th>Crown</th><th>Sites</th><th>Note</th></tr>
                    </thead>
                    <tbody>
                        {(data.species || []).map((s) => (
                            <tr key={s.name}>
                                <td><strong>{s.name}</strong></td>
                                <td><em>{s.botanical}</em></td>
                                <td>{s.water[0].toUpperCase() + s.water.slice(1)}</td>
                                <td>{LEVEL[s.heat]}</td>
                                <td>{{ 1: "Small", 2: "Medium", 3: "Large" }[s.crown]}</td>
                                <td>{[...s.sites, ...(s.ridge ? ["ridge"] : [])].join(", ")}</td>
                                <td className="cell-ellipsis" title={s.note}>{s.note}</td>
                            </tr>
                        ))}
                    </tbody>
                </table>
            </div>
            <p className="faint" style={{ fontSize: 12, margin: "8px 0 0" }}>{data.note}</p>
        </Card>
    );
}
