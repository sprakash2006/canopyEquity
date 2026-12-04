// Chart theme shared by every Recharts chart.

export const SERIES = ["#22396F", "#9A7A26", "#010736", "#7A2230", "#5A6B92", "#383A3F", "#A9B2C7"];

export const AXIS_TICK = { fill: "#000000", fontSize: 11.5, fontFamily: "IBM Plex Sans, system-ui, sans-serif" };

export const AXIS_LINE = { stroke: "#383A3F", strokeOpacity: 0.3 };

export const GRID = { stroke: "#383A3F", strokeOpacity: 0.1, strokeDasharray: "3 4", vertical: false };

export const CURSOR = { fill: "rgba(34, 57, 111, 0.06)" };

// Numeric interval: preserveStartEnd + minTickGap can freeze the tab.
export const tickInterval = (n) => Math.max(0, Math.ceil(n / 6) - 1);
