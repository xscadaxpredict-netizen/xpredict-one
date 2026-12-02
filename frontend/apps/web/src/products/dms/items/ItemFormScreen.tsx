/**
 * DMS -> Items -> NEW ITEM / EDIT ITEM, ON ITS OWN PAGE (the owner,
 * 2026-11-27): the big-form format (`formPageStyles`), laid out as Zoho's --
 *
 *   the item              name, code (optional), goods/service, unit, HSN/SAC, image
 *   ☑ Sales information   selling price, tax, sales description
 *   ☐ Purchase information cost price, purchase description
 *   ☐ Track inventory      opening stock (fixed once saved), reorder point --
 *                          goods only, no accounts; once on it stays on
 *
 * Each section is switched on or off by its tick; at least one is on, and a
 * section that is on needs its price. Only an item with sales information is
 * offered on quotes. No category, no specs. The item is filed where its creator
 * works; who sees it is the territory tree plus Items' sharing default.
 *
 *   items/new?back=…
 *   items/<itemId>/edit?back=…
 */

import { useRef, useState, type FormEvent } from "react";
import {
  Link,
  useNavigate,
  useParams,
  useSearchParams,
} from "react-router-dom";
import { ArrowLeftIcon } from "lucide-react";
import { asProblem } from "@xpredict/api-client";
import {
  formPageStyles as page,
  listPageStyles as listStyles,
} from "@xpredict/ui";

import { useShellContext } from "../../../shell/context";
import { useAccess } from "../../../shell/access";
import type { Item, ItemInput, ItemType } from "./api/items";
import { useCreateItem, useItems, useUpdateItem } from "./hooks/useItems";
import { GST_RATES, UNITS, taxCodeName } from "./itemWords";
import { itemBack } from "./itemFormPath";
import { apiErrorMessage } from "../shared/api/errorMessage";
import styles from "./Items.module.css";

type Errors = Partial<
  Record<
    | "name"
    | "item_code"
    | "unit"
    | "base_price"
    | "cost_price"
    | "opening_stock"
    | "reorder_point"
    | "sections"
    | "form",
    string
  >
>;

const EMPTY: ItemInput = {
  name: "",
  item_code: "",
  item_type: "GOODS",
  unit: "nos",
  hsn: "",
  image: null,
  is_sellable: true,
  base_price: "",
  gst_rate: "18",
  sales_description: "",
  is_purchasable: false,
  cost_price: "",
  purchase_description: "",
  track_inventory: false,
  opening_stock: "",
  reorder_point: "",
};

function inputOf(item: Item): ItemInput {
  return {
    name: item.name,
    item_code: item.item_code ?? "",
    item_type: item.item_type,
    unit: item.unit,
    hsn: item.hsn ?? "",
    image: null,
    is_sellable: Boolean(item.is_sellable),
    base_price: String(Number(item.base_price)),
    gst_rate: String(Number(item.gst_rate)),
    sales_description: item.sales_description ?? "",
    is_purchasable: Boolean(item.is_purchasable),
    cost_price:
      item.cost_price === null || item.cost_price === undefined
        ? ""
        : String(Number(item.cost_price)),
    purchase_description: item.purchase_description ?? "",
    track_inventory: item.track_inventory,
    opening_stock:
      item.opening_stock === null ? "" : String(Number(item.opening_stock)),
    reorder_point:
      item.reorder_point === null ? "" : String(Number(item.reorder_point)),
  };
}

/** Empty, or a number of 0 or more. */
function isQuantity(value: string): boolean {
  return value.trim() === "" || isPrice(value);
}

/** A number of 0 or more (not empty). */
function isPrice(value: string): boolean {
  return (
    value.trim() !== "" && !Number.isNaN(Number(value)) && Number(value) >= 0
  );
}

export function ItemFormScreen() {
  const { membership } = useShellContext();
  const { itemId } = useParams<{ itemId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const back = itemBack(search.get("back"), membership.org_slug);
  const list = `/${membership.org_slug}/dms/items`;
  const { data: items, isPending } = useItems();
  const existing = itemId
    ? items?.find((item) => item.id === itemId)
    : undefined;

  if (itemId && isPending)
    return <p className={listStyles.missing}>Loading the item…</p>;
  if (itemId && !existing) {
    return (
      <p className={listStyles.missing} role="status">
        That item does not exist.{" "}
        <Link to={back} className={listStyles.linkButton}>
          Go back
        </Link>
      </p>
    );
  }

  return (
    <ItemForm
      key={itemId ?? "new"}
      existing={existing}
      onCancel={() => void navigate(back)}
      // A new item opens beside the list; an edit goes back where it came from.
      onSaved={(saved) =>
        void navigate(existing ? back : `${list}/${saved.id}`)
      }
    />
  );
}

/**
 * THE FORM ITSELF -- the page's, and New Item's dialog on a quote or an
 * invoice (`NewItemDialog`, 2026-12-01): one form, so the fields never differ.
 */
export function ItemForm({
  existing,
  initialName = "",
  onCancel,
  onSaved,
}: {
  existing: Item | undefined;
  /** New Item from a line's search: the name typed there. */
  initialName?: string;
  onCancel: () => void;
  onSaved: (saved: Item) => void;
}) {
  const access = useAccess();
  const allowed = access.can(existing ? "dms.item.update" : "dms.item.create");
  const [values, setValues] = useState<ItemInput>(
    existing ? inputOf(existing) : { ...EMPTY, name: initialName },
  );
  const [removeImage, setRemoveImage] = useState(false);
  const [errors, setErrors] = useState<Errors>({});
  const bannerRef = useRef<HTMLParagraphElement>(null);
  const create = useCreateItem();
  const update = useUpdateItem();
  const saving = create.isPending || update.isPending;
  const taxCode = taxCodeName(values.item_type);
  // Tracking stays on once saved, and its opening stock is fixed (the owner).
  const trackedAlready = Boolean(existing?.track_inventory);
  const isService = values.item_type === "SERVICE";

  const set = <K extends keyof ItemInput>(key: K, value: ItemInput[K]) => {
    setValues((current) => ({ ...current, [key]: value }));
    setErrors((current) => ({
      ...current,
      [key]: undefined,
      sections: undefined,
      form: undefined,
    }));
  };

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault();
    const found: Errors = {};
    if (!values.name.trim()) found.name = "An item needs a name.";
    if (!isService && !values.unit) found.unit = "Goods need a unit.";
    if (!values.is_sellable && !values.is_purchasable) {
      found.sections = "Tick Sales information, Purchase information, or both.";
    }
    if (values.is_sellable && !isPrice(values.base_price))
      found.base_price = "Give the selling price, 0 or more.";
    if (values.is_purchasable && !isPrice(values.cost_price))
      found.cost_price = "Give the cost price, 0 or more.";
    if (
      values.track_inventory &&
      !trackedAlready &&
      !isQuantity(values.opening_stock)
    ) {
      found.opening_stock = "Give the opening stock, 0 or more.";
    }
    if (values.track_inventory && !isQuantity(values.reorder_point)) {
      found.reorder_point = "Give the reorder point, 0 or more.";
    }
    if (Object.keys(found).length > 0) {
      setErrors(found);
      return;
    }
    // A price box left empty is not sent (the server keeps what it has).
    const input: Partial<ItemInput> = {
      ...values,
      base_price: values.base_price.trim() || undefined,
      cost_price: values.cost_price.trim() || undefined,
      // Stock figures only for a tracked item; a fixed opening stock is never resent.
      opening_stock:
        values.track_inventory && !trackedAlready
          ? values.opening_stock.trim() || undefined
          : undefined,
      reorder_point: values.track_inventory
        ? values.reorder_point.trim()
        : undefined,
      remove_image: removeImage && !values.image ? true : undefined,
    };
    const onError = (err: unknown) => {
      if (asProblem(err).code === "item_code_taken") {
        setErrors({ item_code: apiErrorMessage(err, "That code is taken.") });
        return;
      }
      setErrors({
        form: apiErrorMessage(err, "The item was not saved. Please try again."),
      });
      requestAnimationFrame(() =>
        bannerRef.current?.scrollIntoView({ block: "start" }),
      );
    };
    if (existing)
      update.mutate(
        { itemId: existing.id, input },
        { onSuccess: onSaved, onError },
      );
    else create.mutate(input as ItemInput, { onSuccess: onSaved, onError });
  };

  const fieldError = (key: keyof Errors) =>
    errors[key] ? (
      <p id={`item-${key}-error`} className={page.fieldError}>
        {errors[key]}
      </p>
    ) : null;

  return (
    <div className={page.page}>
      <header className={page.header}>
        <div className={page.headerRow}>
          <button
            type="button"
            className={page.back}
            onClick={onCancel}
            aria-label="Back"
          >
            <ArrowLeftIcon size={18} aria-hidden="true" />
          </button>
          <div>
            <h1 className={page.title}>
              {existing ? "Edit Item" : "New Item"}
            </h1>
            <p className={page.subtitle}>
              {existing
                ? "Quotes already written keep the price and details they had."
                : "Something you sell, something you buy, or both."}
            </p>
          </div>
        </div>
      </header>

      <form
        id="item-form"
        className={page.body}
        onSubmit={handleSubmit}
        noValidate
      >
        {!allowed && (
          <p className={page.notice}>
            You can view items but not {existing ? "edit" : "add"} them.
          </p>
        )}
        {errors.form && (
          <p ref={bannerRef} className={page.banner} role="alert">
            {errors.form}
          </p>
        )}

        {/* ---- The item ---- */}
        <section className={page.card} aria-labelledby="item-card-item">
          <h2 id="item-card-item" className={page.cardTitle}>
            Item
          </h2>
          <div className={page.pair}>
            <div className={`${page.field} ${page.fieldWide}`}>
              <label className={page.label} htmlFor="item-name">
                Name<span className={page.required}>*</span>
              </label>
              <input
                id="item-name"
                className={page.input}
                value={values.name}
                aria-invalid={errors.name ? true : undefined}
                aria-describedby={errors.name ? "item-name-error" : undefined}
                onChange={(event) => set("name", event.target.value)}
              />
              {fieldError("name")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-code">
                Item code (SKU)
              </label>
              <input
                id="item-code"
                className={page.input}
                value={values.item_code}
                placeholder="e.g. ITM-0007"
                aria-invalid={errors.item_code ? true : undefined}
                aria-describedby={
                  errors.item_code ? "item-item_code-error" : "item-code-hint"
                }
                onChange={(event) => set("item_code", event.target.value)}
              />
              {fieldError("item_code") ?? (
                <p id="item-code-hint" className={page.hint}>
                  Optional. Your own code or the OEM part number; unique when
                  given.
                </p>
              )}
            </div>
            <fieldset
              className={page.field}
              style={{ border: "none", margin: 0, padding: 0 }}
            >
              <legend
                className={page.label}
                style={{ padding: 0, marginBottom: "var(--space-2)" }}
              >
                Type
              </legend>
              <div className={styles.segmented}>
                {(["GOODS", "SERVICE"] as ItemType[]).map((type) => (
                  <label
                    key={type}
                    className={styles.segment}
                    data-checked={String(values.item_type === type)}
                  >
                    <input
                      type="radio"
                      name="item-type"
                      checked={values.item_type === type}
                      disabled={type === "SERVICE" && trackedAlready}
                      onChange={() => {
                        set("item_type", type);
                        // A service is never stocked.
                        if (type === "SERVICE") set("track_inventory", false);
                      }}
                    />
                    {type === "GOODS" ? "Goods" : "Service"}
                  </label>
                ))}
              </div>
            </fieldset>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-unit">
                {/* Required for goods, optional for a service (the owner, 2026-11-27). */}
                Unit{!isService && <span className={page.required}>*</span>}
              </label>
              <select
                id="item-unit"
                className={page.select}
                value={values.unit}
                aria-invalid={errors.unit ? true : undefined}
                aria-describedby={errors.unit ? "item-unit-error" : undefined}
                onChange={(event) => set("unit", event.target.value)}
              >
                {(isService || !values.unit) && (
                  <option value="">
                    {isService ? "No unit" : "Pick a unit"}
                  </option>
                )}
                {UNITS.map((unit) => (
                  <option key={unit} value={unit}>
                    {unit}
                  </option>
                ))}
              </select>
              {fieldError("unit")}
            </div>
            <div className={page.field}>
              <label className={page.label} htmlFor="item-hsn">
                {taxCode} code
              </label>
              <input
                id="item-hsn"
                className={page.input}
                value={values.hsn}
                onChange={(event) => set("hsn", event.target.value)}
              />
            </div>
            <div className={`${page.field} ${page.fieldWide}`}>
              <span className={page.label} id="item-image-label">
                Image
              </span>
              <div className={styles.imageRow}>
                {existing?.image && !removeImage && !values.image && (
                  <img className={styles.thumb} src={existing.image} alt="" />
                )}
                <label className={styles.fileButton}>
                  {values.image
                    ? values.image.name
                    : existing?.image && !removeImage
                      ? "Replace image"
                      : "Choose image"}
                  <input
                    type="file"
                    accept="image/png,image/jpeg"
                    hidden
                    aria-labelledby="item-image-label"
                    onChange={(event) =>
                      set("image", event.target.files?.[0] ?? null)
                    }
                  />
                </label>
                {(values.image || (existing?.image && !removeImage)) && (
                  <button
                    type="button"
                    className={styles.linkButton}
                    onClick={() => {
                      set("image", null);
                      setRemoveImage(true);
                    }}
                  >
                    Remove
                  </button>
                )}
              </div>
            </div>
          </div>
        </section>

        {errors.sections && (
          <p className={page.banner} role="alert">
            {errors.sections}
          </p>
        )}

        {/* ---- Sales information ---- */}
        <section className={page.card} aria-labelledby="item-card-sales">
          <label className={styles.sectionToggle} id="item-card-sales">
            <input
              type="checkbox"
              checked={values.is_sellable}
              onChange={(event) => set("is_sellable", event.target.checked)}
            />
            Sales information
          </label>
          {/* The fields appear only while the section is ticked (the owner, 2026-11-27). */}
          {values.is_sellable && (
            <div className={page.pair}>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-price">
                  Selling price (₹)<span className={page.required}>*</span>
                </label>
                <input
                  id="item-price"
                  className={page.input}
                  inputMode="decimal"
                  value={values.base_price}
                  aria-invalid={errors.base_price ? true : undefined}
                  aria-describedby={
                    errors.base_price
                      ? "item-base_price-error"
                      : "item-price-hint"
                  }
                  onChange={(event) => set("base_price", event.target.value)}
                />
                {fieldError("base_price") ?? (
                  <p id="item-price-hint" className={page.hint}>
                    Per unit, before tax. Quotes copy it.
                  </p>
                )}
              </div>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-gst">
                  Tax
                </label>
                <select
                  id="item-gst"
                  className={page.select}
                  value={values.gst_rate}
                  onChange={(event) => set("gst_rate", event.target.value)}
                >
                  {GST_RATES.map((rate) => (
                    <option key={rate} value={rate}>
                      GST {rate}%
                    </option>
                  ))}
                </select>
              </div>
              <div className={`${page.field} ${page.fieldWide}`}>
                <label className={page.label} htmlFor="item-sales-description">
                  Sales description
                </label>
                <textarea
                  id="item-sales-description"
                  className={page.textarea}
                  rows={3}
                  value={values.sales_description}
                  onChange={(event) =>
                    set("sales_description", event.target.value)
                  }
                />
                <p className={page.hint}>
                  Printed on quote lines under the item's name.
                </p>
              </div>
            </div>
          )}
        </section>

        {/* ---- Purchase information ---- */}
        <section className={page.card} aria-labelledby="item-card-purchase">
          <label className={styles.sectionToggle} id="item-card-purchase">
            <input
              type="checkbox"
              checked={values.is_purchasable}
              onChange={(event) => set("is_purchasable", event.target.checked)}
            />
            Purchase information
          </label>
          {values.is_purchasable && (
            <div className={page.pair}>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-cost">
                  Cost price (₹)<span className={page.required}>*</span>
                </label>
                <input
                  id="item-cost"
                  className={page.input}
                  inputMode="decimal"
                  value={values.cost_price}
                  aria-invalid={errors.cost_price ? true : undefined}
                  aria-describedby={
                    errors.cost_price ? "item-cost_price-error" : undefined
                  }
                  onChange={(event) => set("cost_price", event.target.value)}
                />
                {fieldError("cost_price")}
              </div>
              <div className={`${page.field} ${page.fieldWide}`}>
                <label
                  className={page.label}
                  htmlFor="item-purchase-description"
                >
                  Purchase description
                </label>
                <textarea
                  id="item-purchase-description"
                  className={page.textarea}
                  rows={3}
                  value={values.purchase_description}
                  onChange={(event) =>
                    set("purchase_description", event.target.value)
                  }
                />
              </div>
            </div>
          )}
        </section>

        {/* ---- Inventory (no accounts) ---- */}
        <section className={page.card} aria-labelledby="item-card-inventory">
          <label className={styles.sectionToggle} id="item-card-inventory">
            <input
              type="checkbox"
              checked={values.track_inventory}
              disabled={isService || trackedAlready}
              onChange={(event) => set("track_inventory", event.target.checked)}
            />
            Track inventory for this item
          </label>
          <p className={page.hint}>
            {isService
              ? "Services are not stocked."
              : trackedAlready
                ? "Stock is tracked for this item; tracking stays on."
                : "Goods only. Once switched on, tracking stays on."}
          </p>
          {values.track_inventory && (
            <div className={page.pair}>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-opening-stock">
                  Opening stock ({values.unit})
                </label>
                <input
                  id="item-opening-stock"
                  className={page.input}
                  inputMode="decimal"
                  readOnly={trackedAlready}
                  value={values.opening_stock}
                  placeholder="0"
                  aria-invalid={errors.opening_stock ? true : undefined}
                  aria-describedby={
                    errors.opening_stock
                      ? "item-opening_stock-error"
                      : "item-opening-hint"
                  }
                  onChange={(event) => set("opening_stock", event.target.value)}
                />
                {fieldError("opening_stock") ?? (
                  <p id="item-opening-hint" className={page.hint}>
                    {trackedAlready
                      ? "Fixed once the item is saved."
                      : "What you hold today. It cannot be changed after saving."}
                  </p>
                )}
              </div>
              <div className={page.field}>
                <label className={page.label} htmlFor="item-reorder-point">
                  Reorder point ({values.unit})
                </label>
                <input
                  id="item-reorder-point"
                  className={page.input}
                  inputMode="decimal"
                  value={values.reorder_point}
                  aria-invalid={errors.reorder_point ? true : undefined}
                  aria-describedby={
                    errors.reorder_point
                      ? "item-reorder_point-error"
                      : "item-reorder-hint"
                  }
                  onChange={(event) => set("reorder_point", event.target.value)}
                />
                {fieldError("reorder_point") ?? (
                  <p id="item-reorder-hint" className={page.hint}>
                    Optional. The item is marked low on stock at or below it.
                  </p>
                )}
              </div>
            </div>
          )}
        </section>
      </form>

      <footer className={page.footer}>
        <button
          type="submit"
          form="item-form"
          className={page.btnPrimary}
          disabled={saving || !allowed}
        >
          {saving ? "Saving…" : "Save Item"}
        </button>
        <button
          type="button"
          className={page.btnSecondary}
          onClick={onCancel}
          disabled={saving}
        >
          Cancel
        </button>
      </footer>
    </div>
  );
}
