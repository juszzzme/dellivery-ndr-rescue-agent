import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "@/components/shell/AppShell";
import { BrandsPage } from "@/pages/BrandsPage";
import { InboxPage } from "@/pages/InboxPage";
import { LandingPage } from "@/pages/LandingPage";
import { NdrTablePage } from "@/pages/NdrTablePage";
import { OverviewPage } from "@/pages/OverviewPage";

export function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/" element={<LandingPage />} />

        <Route element={<AppShell />}>
          <Route path="/overview" element={<OverviewPage />} />
          <Route path="/inbox" element={<InboxPage />} />
          <Route path="/ndr" element={<NdrTablePage />} />
          <Route path="/brands" element={<BrandsPage />} />
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </BrowserRouter>
  );
}

export default App;
