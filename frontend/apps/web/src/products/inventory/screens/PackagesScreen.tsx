import { useShellContext } from "../../../shell/context";
import { PackagesScreen as DmsPackagesScreen } from "../packages/PackagesScreen";

export function PackagesScreen() {
  const { membership } = useShellContext();
  return <DmsPackagesScreen basePath={`/${membership.org_slug}/inventory/logistics/packages`} />;
}
