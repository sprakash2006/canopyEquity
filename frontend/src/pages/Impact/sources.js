export function sourceLabel(s) {
    if (!s) return "";
    const res = `${Math.round(s.resolution_m)} m`;
    if (s.source === "current") return `Current run · ${res}`;
    const date = s.created_at ? new Date(s.created_at).toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short" }) : s.source;
    return `Archived ${date} · ${res}`;
}

// Current run when it has scores, else the newest archived run that does.
export function pickDefaultSource(list) {
    if (!list?.length) return null;
    const current = list.find((s) => s.source === "current");
    if (current?.has_scores) return "current";
    return (list.find((s) => s.has_scores) || current || list[0]).source;
}
