import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import "./styles/index.css";

const Landing = lazy(() => import("./pages/Landing"));
const Shell = lazy(() => import("./components/layout/Shell"));
const NewMatch = lazy(() => import("./pages/NewMatch"));
const Matches = lazy(() => import("./pages/Matches"));
const MatchPage = lazy(() => import("./pages/MatchPage"));
const ReelPage = lazy(() => import("./pages/ReelPage"));
const Desk = lazy(() => import("./pages/Desk"));
const Watch = lazy(() => import("./pages/Watch"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <BrowserRouter>
      <Suspense fallback={null}>
        <Routes>
          <Route path="/" element={<Landing />} />
          <Route path="/app" element={<Shell />}>
            <Route index element={<NewMatch />} />
            <Route path="matches" element={<Matches />} />
            <Route path="match/:id" element={<MatchPage />} />
            <Route path="match/:id/reel" element={<ReelPage />} />
            <Route path="desk" element={<Desk />} />
          </Route>
          <Route path="/watch/:id" element={<Watch />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </Suspense>
    </BrowserRouter>
  </StrictMode>,
);
