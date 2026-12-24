/** Server state for receives, shipments, Home and Reports (2026-12-23). */

import { useOrgMutation, useOrgQuery } from "@xpredict/api-client";

import { itemKeys } from "../../dms/items/hooks/useItems";
import { purchaseKeys } from "../../dms/purchase/api/keys";
import { salesKeys } from "../../dms/sales/api/keys";
import { inventoryKeys } from "../api/keys";
import {
  cancelShipment,
  createReceive,
  deliverShipment,
  fetchDashboard,
  fetchReceivableOrders,
  fetchReceives,
  fetchShipments,
  fetchStockSummary,
  shipPackage,
  updateTransport,
  voidReceive,
  type ReceiveInput,
  type ShipInput,
  type TransportInput,
} from "../api/movement";
import { FRESH } from "./useStock";

const received = [inventoryKeys.all(), itemKeys.all(), purchaseKeys.orders()];
const shipped = [inventoryKeys.all(), salesKeys.packages()];

export const useReceivableOrders = () =>
  useOrgQuery({ key: inventoryKeys.receivable(), queryFn: fetchReceivableOrders, ...FRESH });

export const useReceives = () =>
  useOrgQuery({ key: inventoryKeys.receives(), queryFn: fetchReceives, ...FRESH });

export const useCreateReceive = () =>
  useOrgMutation({
    mutationFn: (org, v: { input: ReceiveInput; files: File[] }) =>
      createReceive(org, v.input, v.files),
    invalidates: received,
  });

export const useVoidReceive = () =>
  useOrgMutation({
    mutationFn: (org, v: { id: string; reason: string }) => voidReceive(org, v.id, v.reason),
    invalidates: received,
  });

export const useShipments = () =>
  useOrgQuery({ key: inventoryKeys.shipments(), queryFn: fetchShipments, ...FRESH });

export const useShipPackage = () =>
  useOrgMutation({
    mutationFn: (org, v: { packageId: string; input: ShipInput }) =>
      shipPackage(org, v.packageId, v.input),
    invalidates: shipped,
  });

export const useUpdateTransport = () =>
  useOrgMutation({
    mutationFn: (org, v: { id: string; input: TransportInput }) =>
      updateTransport(org, v.id, v.input),
    invalidates: shipped,
  });

export const useDeliverShipment = () =>
  useOrgMutation({
    mutationFn: (org, v: { id: string; delivered_on: string; received_by: string }) =>
      deliverShipment(org, v.id, { delivered_on: v.delivered_on, received_by: v.received_by }),
    invalidates: shipped,
  });

export const useCancelShipment = () =>
  useOrgMutation({
    mutationFn: (org, id: string) => cancelShipment(org, id),
    invalidates: shipped,
  });

export const useInventoryDashboard = () =>
  useOrgQuery({ key: inventoryKeys.dashboard(), queryFn: fetchDashboard, ...FRESH });

export const useStockSummary = (from: string, to: string) =>
  useOrgQuery({
    key: inventoryKeys.summary(from, to),
    queryFn: (org) => fetchStockSummary(org, from, to),
    ...FRESH,
  });
