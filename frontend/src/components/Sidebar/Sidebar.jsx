import { NavLink } from "react-router-dom";

import Icon, { BrandMark } from "../Icon/Icon";
import { NAV_GROUPS, pad2 } from "../../layouts/nav";

export default function Sidebar({ collapsed = false, setCollapsed }) {
    const toggle = () => setCollapsed && setCollapsed(!collapsed);

    return (
        <aside className="sidebar">
            <div className="sb-brand">
                <BrandMark size={30} />
                {!collapsed && <span className="sb-brand-name">CanopyAI</span>}
            </div>

            <nav className="sb-nav" aria-label="Main navigation">
                {NAV_GROUPS.map((group) => (
                    <div className="sb-group" key={group.label}>
                        <span className="eyebrow sb-label">{group.label}</span>
                        {group.items.map((item) => (
                            <NavLink
                                key={item.path}
                                to={item.path}
                                end={item.path === "/"}
                                className={({ isActive }) => `sb-item${isActive ? " active" : ""}`}
                                title={collapsed ? item.title : undefined}
                            >
                                <Icon name={item.icon} size={18} />
                                {!collapsed && <span className="sb-item-text">{item.title}</span>}
                                {!collapsed && item.stage && <span className="sb-num">{pad2(item.stage)}</span>}
                            </NavLink>
                        ))}
                    </div>
                ))}
            </nav>

            <div className="sb-foot">
                <button
                    type="button"
                    className="sb-toggle"
                    onClick={toggle}
                    aria-label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                    title={collapsed ? "Expand sidebar" : "Collapse sidebar"}
                >
                    <Icon name={collapsed ? "chevron-right" : "chevron-left"} size={18} />
                    {!collapsed && <span>Collapse</span>}
                </button>
            </div>
        </aside>
    );
}
