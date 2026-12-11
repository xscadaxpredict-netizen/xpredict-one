import { useShellContext } from "../../../shell/context";
import { PackageFormScreen as DmsPackageFormScreen } from "../../dms/sales/screens/PackageFormScreen";

export function PackageFormScreen() {
  const { membership } = useShellContext();
  return (
    <DmsPackageFormScreen
      packagesPath={`/${membership.org_slug}/inventory/logistics/packages`}
    />
  );
}
