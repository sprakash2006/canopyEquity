// Navigation model shared by the sidebar and the top bar.
export const NAV_GROUPS = [
    {
        label: "Workspace",
        items: [{ title: "Dashboard", icon: "dashboard", path: "/" }],
    },
    {
        label: "Pipeline",
        items: [
            { title: "Upload", icon: "upload", path: "/upload", stage: 1 },
            { title: "AI analysis", icon: "analysis", path: "/analysis", stage: 2 },
            { title: "Map viewer", icon: "map", path: "/map", stage: 3 },
            { title: "Impact hexagons", icon: "hexagon", path: "/impact", stage: 4 },
            { title: "Ward ranking", icon: "ranking", path: "/ranking", stage: 5 },
            { title: "Recommendations", icon: "tree", path: "/recommendations", stage: 6 },
            { title: "Planner", icon: "sliders", path: "/planner", stage: 7 },
        ],
    },
    {
        label: "Output",
        items: [
            { title: "Reports", icon: "report", path: "/reports", stage: 8 },
            { title: "Downloads", icon: "download", path: "/downloads", stage: 9 },
        ],
    },
    {
        label: "System",
        items: [
            { title: "Run history", icon: "history", path: "/runs" },
            { title: "Settings", icon: "settings", path: "/settings" },
        ],
    },
];

export const NAV_ITEMS = NAV_GROUPS.flatMap((g) => g.items.map((item) => ({ ...item, group: g.label })));

export const STAGE_COUNT = NAV_ITEMS.filter((i) => i.stage).length;

export const pad2 = (n) => String(n).padStart(2, "0");

// Longest matching path wins, so /impact/12_4 resolves to Impact hexagons.
export function findNavItem(pathname) {
    return NAV_ITEMS.filter((i) => i.path === pathname || (i.path !== "/" && pathname.startsWith(`${i.path}/`)))
        .sort((a, b) => b.path.length - a.path.length)[0] || NAV_ITEMS[0];
}
