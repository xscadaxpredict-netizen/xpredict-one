import { useNavigate, useParams, useSearchParams } from "react-router-dom";

import { useShellContext } from "../../../../shell/context";
import { safeBack } from "../../sales/quoteFormPath";
import { useVendor } from "../hooks/usePurchase";
import { VendorForm } from "../components/VendorForm";

export function VendorFormScreen({
  vendorsPath: customVendorsPath,
}: {
  vendorsPath?: string;
} = {}) {
  const { membership } = useShellContext();
  const { vendorId } = useParams<{ vendorId: string }>();
  const [search] = useSearchParams();
  const navigate = useNavigate();
  const vendorsPath = customVendorsPath ?? `/${membership.org_slug}/dms/purchase/vendors`;
  const rawBack = search.get("back");
  const back = customVendorsPath
    ? rawBack && rawBack.startsWith(`/${membership.org_slug}/`) && !rawBack.startsWith("//")
      ? rawBack
      : vendorsPath
    : rawBack
      ? safeBack(rawBack, membership.org_slug)
      : vendorsPath;

  const { data: existing, isPending } = useVendor(vendorId);

  if (vendorId && isPending) {
    return null;
  }

  return (
    <VendorForm
      key={existing?.id ?? "new"}
      variant="page"
      existing={existing}
      onCancel={() => void navigate(back)}
      onSaved={(saved) => void navigate(`${vendorsPath}/${saved.id}`)}
    />
  );
}
