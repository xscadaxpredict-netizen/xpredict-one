import { useShellContext } from "../../../shell/context";
import { VendorFormScreen as DmsVendorFormScreen } from "../../dms/purchase/screens/VendorFormScreen";

export function VendorFormScreen() {
  const { membership } = useShellContext();
  return (
    <DmsVendorFormScreen vendorsPath={`/${membership.org_slug}/procurement/suppliers/vendors`} />
  );
}
