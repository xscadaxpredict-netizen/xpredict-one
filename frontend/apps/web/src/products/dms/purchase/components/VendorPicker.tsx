import { SearchPicker } from "../../../../shared/components/SearchPicker";
import type { Vendor } from "../api/types";

interface VendorPickerProps {
  vendors: Vendor[] | undefined;
  value: string;
  selectedId: string | null;
  onType: (name: string) => void;
  onPick: (vendor: Vendor) => void;
  onAddNew?: (name: string) => void;
  disabled?: boolean;
  inputId?: string;
}

export function VendorPicker({
  vendors,
  inputId = "po-vendor",
  ...props
}: VendorPickerProps) {
  return (
    <SearchPicker
      {...props}
      items={vendors}
      inputId={inputId}
      noun={{ one: "vendor", many: "vendors" }}
      meta={(v) =>
        [
          v.rating_count ? `★ ${(v.rating ?? 0).toFixed(1)} (${String(v.rating_count)})` : "",
          v.source_of_supply,
          v.mobile || v.work_phone,
          v.email,
        ]
          .filter(Boolean)
          .join(" · ")
      }
    />
  );
}
