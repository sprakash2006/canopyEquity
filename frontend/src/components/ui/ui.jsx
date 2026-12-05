import Icon from "../Icon/Icon";

// Shared UI kit. All styling lives in styles/globals.css.

export function PageHead({ title, meta, children }) {
    return (
        <header className="page-head">
            <div>
                <h1>{title}</h1>
                {meta && <p className="page-meta">{meta}</p>}
            </div>
            {children}
        </header>
    );
}

export function Card({ title, sub, action, flush = false, className = "", children }) {
    return (
        <section className={`card${flush ? " flush" : ""}${className ? ` ${className}` : ""}`}>
            {(title || action) && (
                <div className="card-head">
                    <div>
                        {title && <h3 className="card-title">{title}</h3>}
                        {sub && <p className="card-sub">{sub}</p>}
                    </div>
                    {action}
                </div>
            )}
            {children}
        </section>
    );
}

export function Kpi({ label, value, hint, tone = "navy" }) {
    const text = value === undefined || value === null || value === "" ? "--" : String(value);
    return (
        <div className={`kpi tone-${tone}`}>
            <span className="eyebrow kpi-label">{label}</span>
            <strong className="kpi-value" title={text}>{text}</strong>
            {hint && <span className="kpi-hint" title={hint}>{hint}</span>}
        </div>
    );
}

export function Badge({ tone = "navy", children }) {
    return <span className={`badge tone-${tone}`}>{children}</span>;
}

export function Note({ tone = "navy", icon = "info", children }) {
    return (
        <div className={`note tone-${tone}`} role={tone === "crimson" ? "alert" : undefined}>
            <Icon name={icon} size={16} />
            <div>{children}</div>
        </div>
    );
}

export function Loading({ label = "Loading" }) {
    return (
        <div className="loading-line" role="status">
            <Icon name="spinner" size={16} />
            {label}
        </div>
    );
}

export function Empty({ children }) {
    return <div className="empty">{children}</div>;
}

// Priority classes, most to least urgent. Colours run red (plant first) to
// green (low need), the same scale as the continuous ramp in impactRamp.jsx.
export const PRIORITIES = [
    { key: "VERY HIGH", label: "Very high", color: "#D73027", tone: "p-vh" },
    { key: "HIGH", label: "High", color: "#FC8D59", tone: "p-h" },
    { key: "MEDIUM", label: "Medium", color: "#F2C94C", tone: "p-m" },
    { key: "LOW", label: "Low", color: "#91CF60", tone: "p-l" },
    { key: "VERY LOW", label: "Very low", color: "#1A9850", tone: "p-vl" },
];

export function priorityInfo(value) {
    const key = String(value || "").toUpperCase();
    return PRIORITIES.find((p) => p.key === key) || null;
}

export function PriorityBadge({ value }) {
    const info = priorityInfo(value);
    if (!info) return <span className="faint">--</span>;
    return <Badge tone={info.tone}>{info.label}</Badge>;
}

// Indian digit grouping; "--" for missing values.
export function fmt(value, digits = 0) {
    const n = Number(value);
    if (value === null || value === undefined || value === "" || !Number.isFinite(n)) return "--";
    return n.toLocaleString("en-IN", { maximumFractionDigits: digits, minimumFractionDigits: digits });
}
