import { Navigate, Route, Routes } from "react-router-dom";

import { AssetsScreen } from "./assets/AssetsScreen";
import { AssetFormScreen } from "./assets/AssetFormScreen";

/**
 * DMS -> SERVICES (the owner, 2026-12-01, rebuilt after Zoho FSM): Assets
 * first -- the list, an asset beside it at `assets/<id>`, and New / Edit on
 * their own page. `new` is a fixed segment, so it wins over `:assetId`. More
 * sub-modules (AMC plans, requests, work orders, visits) join as they are built.
 */
export default function ServicesRoutes() {
  return (
    <Routes>
      <Route index element={<Navigate to="assets" replace />} />
      <Route path="assets" element={<AssetsScreen />} />
      <Route path="assets/new" element={<AssetFormScreen />} />
      <Route path="assets/:assetId/edit" element={<AssetFormScreen />} />
      <Route path="assets/:assetId" element={<AssetsScreen />} />
      <Route path="*" element={<Navigate to="assets" replace />} />
    </Routes>
  );
}
