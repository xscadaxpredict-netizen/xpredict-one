import { MinusIcon, PackageIcon, PlusIcon, ShoppingCartIcon } from "lucide-react";
import { RowMenu, listPageStyles as listStyles } from "@xpredict/ui";

import type { Item } from "../../dms/items/api/items";
import { isLowStock, quantity, rupees } from "../../dms/items/itemWords";
import styles from "../Ecommerce.module.css";

interface ProductCardProps {
  item: Item;
  cartQty: number;
  canUpdate: boolean;
  onAddToCart: (item: Item) => void;
  onUpdateQty: (itemId: string, delta: number) => void;
  onEdit: (item: Item) => void;
}

export function ProductCard({
  item,
  cartQty,
  canUpdate,
  onAddToCart,
  onUpdateQty,
  onEdit,
}: ProductCardProps) {
  const low = isLowStock(item);

  return (
    <div className={styles.card}>
      <div className={styles.cardActions}>
        <RowMenu
          label={`Actions for ${item.name}`}
          items={[
            {
              label: "Edit Item",
              disabled: !canUpdate,
              onSelect: () => onEdit(item),
            },
          ]}
        />
      </div>

      <div className={styles.thumb} style={{ height: "160px" }}>
        {item.image ? (
          <img
            src={item.image}
            alt={item.name}
            style={{ width: "100%", height: "100%", objectFit: "contain" }}
          />
        ) : (
          <PackageIcon size={48} />
        )}
      </div>

      <div className={styles.cardTitle}>{item.name}</div>

      <div className={styles.metaRow}>
        {item.item_code && <span>{item.item_code}</span>}
        {item.hsn && <span>HSN {item.hsn}</span>}
        <span>GST {Number(item.gst_rate)}%</span>
        {item.track_inventory && item.stock_on_hand !== null && (
          <span style={{ color: low ? "#b91c1c" : "#15803d", fontWeight: 600 }}>
            {low ? "Low stock" : `${quantity(item.stock_on_hand)} ${item.unit || ""} left`}
          </span>
        )}
      </div>

      <div className={styles.cardDesc}>{item.sales_description || "Ready to order"}</div>

      <div className={styles.priceRow}>
        <span className={styles.price}>{rupees(item.base_price)}</span>
        {item.unit && (
          <span style={{ fontSize: "0.75rem", color: "var(--color-text-3)" }}>
            / {item.unit}
          </span>
        )}
      </div>

      {cartQty > 0 ? (
        <div
          style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            marginTop: "6px",
            padding: "5px 10px",
            borderRadius: "var(--radius-md)",
            border: "1px solid var(--color-primary)",
            background: "var(--color-primary-050)",
          }}
        >
          <button
            type="button"
            className={styles.qtyBtn}
            aria-label={`Decrease ${item.name}`}
            onClick={() => onUpdateQty(item.id, -1)}
          >
            <MinusIcon size={12} />
          </button>
          <span style={{ fontWeight: 700, fontSize: "0.85rem" }}>{cartQty} in cart</span>
          <button
            type="button"
            className={styles.qtyBtn}
            aria-label={`Increase ${item.name}`}
            onClick={() => onUpdateQty(item.id, 1)}
          >
            <PlusIcon size={12} />
          </button>
        </div>
      ) : (
        <button
          type="button"
          className={listStyles.primaryButton}
          style={{ width: "100%", justifyContent: "center", marginTop: "6px" }}
          onClick={() => onAddToCart(item)}
        >
          <ShoppingCartIcon size={15} />
          Add to Cart
        </button>
      )}
    </div>
  );
}
