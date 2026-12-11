import { useParams } from "react-router-dom";
import { useShellContext } from "../../../../shell/context";
import { useTools } from "../api/tools";
import type { MaterialType } from "../api/types";

export function useMarketingKit() {
  const { orgSlug } = useParams<{ orgSlug: string }>();
  const { membership } = useShellContext();
  const tools = useTools(orgSlug || membership.org_slug);

  const addMaterial = (_type: MaterialType, item: FormData) => {
    return tools.uploadMaterial(item);
  };

  const updateMaterial = (_type: MaterialType, _id: string, _updates: any) => {
    // Currently API doesn't support PATCH for materials, so we'll just ignore for now or implement later
    console.warn("Update material not implemented yet via API");
  };

  const deleteMaterial = (_type: MaterialType | string, id: string) => {
    return tools.deleteMaterial(id);
  };

  return {
    brochures: tools.brochures,
    videos: tools.videos,
    ads: tools.ads,
    addMaterial,
    updateMaterial,
    deleteMaterial,
    isPending: tools.marketingPending,
    isUploading: tools.uploadPending,
  };
}
