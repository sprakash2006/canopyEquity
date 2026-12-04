// CanopyAI icon set: 24px grid, 1.6 stroke, round caps and joins, no fills.

const PATHS = {
    dashboard: "M4 4h7v7H4z M13 4h7v4h-7z M13 10h7v10h-7z M4 13h7v7H4z",
    upload: "M12 15V4 M7.5 8.5 12 4l4.5 4.5 M4 15v3.5A1.5 1.5 0 0 0 5.5 20h13a1.5 1.5 0 0 0 1.5-1.5V15",
    analysis: "M4 8V5.5A1.5 1.5 0 0 1 5.5 4H8 M16 4h2.5A1.5 1.5 0 0 1 20 5.5V8 M20 16v2.5a1.5 1.5 0 0 1-1.5 1.5H16 M8 20H5.5A1.5 1.5 0 0 1 4 18.5V16 M8 15l2.5-3.5 2.5 2 3-4.5",
    map: "M3 6.5 9 4l6 2.5L21 4v13.5L15 20l-6-2.5L3 20z M9 4v13.5 M15 6.5V20",
    ranking: "M4 13h4v7H4z M10 5h4v15h-4z M16 10h4v10h-4z",
    tree: "M12 3.5a4.6 4.6 0 0 1 4.3 3 3.9 3.9 0 0 1-.3 7.5H8a3.9 3.9 0 0 1-.3-7.5 4.6 4.6 0 0 1 4.3-3z M12 14v6.5 M12 17.5l-2.5-2 M12 16.5l2.5-2 M8.5 20.5h7",
    report: "M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8z M14 3v5h5 M8.5 17v-3 M12 17v-5 M15.5 17v-2",
    download: "M12 4v11 M7.5 10.5 12 15l4.5-4.5 M5 20h14",
    history: "M3.5 12a8.5 8.5 0 1 0 2.5-6 M3.5 4v4h4 M12 8v4l3 2",
    settings: "M4 7h9 M17 7h3 M4 17h3 M11 17h9 M15 5a2 2 0 1 1 0 4 2 2 0 1 1 0-4z M9 15a2 2 0 1 1 0 4 2 2 0 1 1 0-4z",
    "chevron-left": "M14.5 6l-6 6 6 6",
    "chevron-right": "M9.5 6l6 6-6 6",
    "chevron-down": "M6 9.5l6 6 6-6",
    check: "M5 12.5 9.5 17 19 7.5",
    "check-circle": "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18z M8 12.2l2.7 2.7L16 9.5",
    "x-circle": "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18z M9 9l6 6 M15 9l-6 6",
    alert: "M10.3 4.9 2.9 18a2 2 0 0 0 1.7 3h14.8a2 2 0 0 0 1.7-3L13.7 4.9a2 2 0 0 0-3.4 0z M12 10v4 M12 17.2v.01",
    info: "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18z M12 11v5 M12 7.8v.01",
    spinner: "M12 3a9 9 0 1 0 9 9",
    play: "M8 5.5v13l10-6.5z",
    satellite: "M6 3l3 3-3 3-3-3z M18 15l3 3-3 3-3-3z M12 8.5l3.5 3.5-3.5 3.5L8.5 12z M7.5 7.5l2.3 2.3 M14.2 14.2l2.3 2.3 M16.5 3.5a4 4 0 0 1 4 4",
    file: "M14 3H6.5A1.5 1.5 0 0 0 5 4.5v15A1.5 1.5 0 0 0 6.5 21h11a1.5 1.5 0 0 0 1.5-1.5V8z M14 3v5h5",
    table: "M4 5h16v14H4z M4 10h16 M4 14.5h16 M10 10v9",
    database: "M5 6c0-1.7 3.1-3 7-3s7 1.3 7 3-3.1 3-7 3-7-1.3-7-3z M5 6v12c0 1.7 3.1 3 7 3s7-1.3 7-3V6 M5 12c0 1.7 3.1 3 7 3s7-1.3 7-3",
    raster: "M4 4h16v16H4z M4 9.3h16 M4 14.7h16 M9.3 4v16 M14.7 4v16",
    layers: "M12 4 3 8.5l9 4.5 9-4.5z M3 12.5l9 4.5 9-4.5 M3 16.5l9 4.5 9-4.5",
    pin: "M12 21s-6.5-6-6.5-11a6.5 6.5 0 0 1 13 0c0 5-6.5 11-6.5 11z M12 7.5a2.5 2.5 0 1 1 0 5 2.5 2.5 0 1 1 0-5z",
    rupee: "M7 4.5h10 M7 9h10 M7 4.5h3a4.5 4.5 0 0 1 0 9H7l7.5 6.5",
    thermometer: "M10 14.5V5a2 2 0 0 1 4 0v9.5a4 4 0 1 1-4 0z M12 9v7",
    leaf: "M5 19c0-8 5-13 14-14 0 9-5 14-13 14z M5 19l8-8",
    target: "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18z M12 7.5a4.5 4.5 0 1 1 0 9 4.5 4.5 0 1 1 0-9z M12 12v.01",
    close: "M6 6l12 12 M18 6 6 18",
    plus: "M12 5v14 M5 12h14",
    clock: "M12 3a9 9 0 1 1 0 18 9 9 0 1 1 0-18z M12 7.5V12l3 2",
    "arrow-right": "M5 12h14 M13 6l6 6-6 6",
    server: "M4 5h16v6H4z M4 13h16v6H4z M7.5 8v.01 M7.5 16v.01",
    sliders: "M5 4v6 M5 14v6 M12 4v3 M12 11v9 M19 4v9 M19 17v3 M3 12h4 M10 9h4 M17 15h4",
    search: "M10.5 4a6.5 6.5 0 1 1 0 13 6.5 6.5 0 1 1 0-13z M15.5 15.5 20 20",
    hexagon: "M12 3l7.8 4.5v9L12 21l-7.8-4.5v-9z M12 8.2l3.3 1.9v3.8L12 15.8l-3.3-1.9v-3.8z",
    cloud: "M7 18a4 4 0 0 1-.5-8 5.5 5.5 0 0 1 10.6-1.5A4.5 4.5 0 0 1 17 18z",
};

export default function Icon({ name, size = 18, className = "", title, strokeWidth = 1.6, ...rest }) {
    const d = PATHS[name];
    if (!d) return null;
    return (
        <svg
            className={`icon${name === "spinner" ? " icon-spin" : ""}${className ? ` ${className}` : ""}`}
            width={size}
            height={size}
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            strokeWidth={strokeWidth}
            strokeLinecap="round"
            strokeLinejoin="round"
            aria-hidden={title ? undefined : true}
            role={title ? "img" : undefined}
            {...rest}
        >
            {title && <title>{title}</title>}
            <path d={d} />
        </svg>
    );
}

// Brand mark: a canopy crown on a midnight tile. `reversed` draws it snow on
// transparent (for dark covers); default is cream on midnight.
export function BrandMark({ size = 30, reversed = false }) {
    return (
        <svg className="brand-mark" width={size} height={size} viewBox="0 0 32 32" aria-hidden="true">
            {!reversed && <rect width="32" height="32" rx="8" fill="#010736" />}
            <g fill="none" stroke={reversed ? "#FFFAFA" : "#FCF1D0"} strokeWidth="1.9" strokeLinecap="round" strokeLinejoin="round">
                <path d="M16 6.5a5.4 5.4 0 0 1 5 3.4 4.4 4.4 0 0 1-.6 8.6h-8.8a4.4 4.4 0 0 1-.6-8.6 5.4 5.4 0 0 1 5-3.4z" />
                <path d="M16 18.5v7 M16 22l-2.6-2.2 M16 21l2.6-2.2" />
            </g>
        </svg>
    );
}
