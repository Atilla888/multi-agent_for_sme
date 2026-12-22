import { brandIconSvg } from "@/lib/brand";

export const contentType = "image/svg+xml";

/** Browser tab icon, drawn from the same logo as the rest of the app. */
export default function Icon() {
  return new Response(brandIconSvg(), { headers: { "Content-Type": contentType } });
}
