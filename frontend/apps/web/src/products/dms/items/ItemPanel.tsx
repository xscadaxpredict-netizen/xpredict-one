/**
 * An item, opened beside DMS -> Items (the owner, 2026-11-27). The shared side
 * panel: header with the name, code and the row's own ⋮, a fixed tab row, and
 * the tab scrolling.
 *
 *   Details   the item (code, type, unit, HSN/SAC, territory, quotes), then
 *             Sales information and Purchase information, each when on, and
 *             Inventory (stock on hand, opening stock, reorder point)
 */

import { useState, type ReactNode } from "react";
import { DetailPanel, recordPanelStyles as panel } from "@xpredict/ui";

import type { Item } from "./api/items";
import {
  ITEM_TYPE_LABEL,
  rupees,
  taxCodeName,
} from "./itemWords";
import { appName } from "../../../shared/createdIn";
import styles from "./Items.module.css";

interface ItemPanelProps {
  item: Item;
  /** The row's ⋮, drawn again in the header. */
  menu: ReactNode;
  onClose: () => void;
  /** Inventory only (2026-12-22): a tracked item's Stock tab. */
  stockTab?: ReactNode;
}

export function ItemPanel({ item, menu, onClose, stockTab }: ItemPanelProps) {
  const hasStock = Boolean(stockTab) && item.track_inventory;
  const [tab, setTab] = useState<"details" | "stock">("details");
  const showing = hasStock ? tab : "details";
  return (
    <DetailPanel
      label={item.name}
      onClose={onClose}
      header={
        <>
          <div className={panel.heading}>
            <h2 className={panel.name}>{item.name}</h2>
            <p className={panel.description}>
              {[
                item.item_code,
                ITEM_TYPE_LABEL[item.item_type],
                item.unit && `per ${item.unit}`,
              ]
                .filter(Boolean)
                .join(" · ")}
            </p>
          </div>
          {menu}
        </>
      }
    >
      <div
        className={panel.tabs}
        role="tablist"
        aria-label={`${item.name} details`}
      >
        <button
          type="button"
          role="tab"
          id="item-tab-details"
          aria-selected={showing === "details"}
          aria-controls="item-panel-details"
          className={panel.tab}
          onClick={() => setTab("details")}
        >
          Details
        </button>
        {hasStock && (
          <button
            type="button"
            role="tab"
            id="item-tab-stock"
            aria-selected={showing === "stock"}
            aria-controls="item-panel-stock"
            className={panel.tab}
            onClick={() => setTab("stock")}
          >
            Stock
          </button>
        )}
      </div>

      {showing === "stock" && (
        <div
          role="tabpanel"
          id="item-panel-stock"
          aria-labelledby="item-tab-stock"
          className={panel.panel}
        >
          <div className={panel.scroll}>{stockTab}</div>
        </div>
      )}

      <div
        role="tabpanel"
        id="item-panel-details"
        aria-labelledby="item-tab-details"
        className={panel.panel}
        hidden={showing !== "details"}
      >
        <div className={panel.scroll}>
          {item.image && (
            <img className={styles.thumb} src={item.image} alt={item.name} />
          )}

          <dl className={styles.details}>
            <Fact label="Item code">{item.item_code}</Fact>
            <Fact label="Status">
              <span
                className={styles.status}
                data-active={String(item.is_active)}
              >
                {item.is_active ? "Active" : "Inactive"}
              </span>
            </Fact>
            <Fact label="Type">{ITEM_TYPE_LABEL[item.item_type]}</Fact>
            <Fact label="Unit">{item.unit}</Fact>
            <Fact label={`${taxCodeName(item.item_type)} code`}>
              {item.hsn}
            </Fact>
            <Fact label="Territory">
              {item.territory_name}
              {/* R3: shared organisation items -- read-only from a territory. */}
              {item.shared &&
                (item.editable
                  ? " · Shared with every territory"
                  : " · Shared by the organisation: you can use it, not change it")}
            </Fact>
            <Fact label="Created in">{appName(item.source_app)}</Fact>
            <Fact label="Used in">
              {item.quote_count === 1
                ? "1 quote"
                : `${String(item.quote_count)} quotes`}
            </Fact>
          </dl>

          <section
            aria-labelledby="item-sales-heading"
            className={styles.panelSection}
          >
            <h3 id="item-sales-heading" className={styles.panelHeading}>
              Sales information
            </h3>
            {item.is_sellable ? (
              <dl className={styles.details}>
                <Fact label="Selling price">{rupees(item.base_price)}</Fact>
                <Fact label="Tax">GST {Number(item.gst_rate)}%</Fact>
                <Fact label="Sales description" wide>
                  {item.sales_description}
                </Fact>
              </dl>
            ) : (
              <p className={styles.off}>Not sold: never offered on quotes.</p>
            )}
          </section>

          <section
            aria-labelledby="item-purchase-heading"
            className={styles.panelSection}
          >
            <h3 id="item-purchase-heading" className={styles.panelHeading}>
              Purchase information
            </h3>
            {item.is_purchasable ? (
              <dl className={styles.details}>
                <Fact label="Cost price">
                  {item.cost_price === null || item.cost_price === undefined
                    ? null
                    : rupees(item.cost_price)}
                </Fact>
                <Fact label="Purchase description" wide>
                  {item.purchase_description}
                </Fact>
              </dl>
            ) : (
              <p className={styles.off}>Not bought.</p>
            )}
          </section>

        </div>
      </div>
    </DetailPanel>
  );
}

function Fact({
  label,
  wide,
  children,
}: {
  label: string;
  wide?: boolean;
  children: ReactNode;
}) {
  const empty = children === null || children === undefined || children === "";
  return (
    <div className={wide ? styles.wide : undefined}>
      <dt>{label}</dt>
      <dd>{empty ? "—" : children}</dd>
    </div>
  );
}
