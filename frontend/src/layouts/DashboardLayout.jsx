import { Outlet } from "react-router-dom";
import { useState } from "react";

import Sidebar from "../components/Sidebar/Sidebar";
import Header from "../components/Header/Header";

const DashboardLayout = () => {
    const [sidebarCollapsed, setSidebarCollapsed] = useState(false);

    return (
        <div className={`app${sidebarCollapsed ? " is-collapsed" : ""}`}>
            <Sidebar collapsed={sidebarCollapsed} setCollapsed={setSidebarCollapsed} />
            <div className="main">
                <Header />
                <main className="content">
                    <Outlet />
                </main>
            </div>
        </div>
    );
};

export default DashboardLayout;
