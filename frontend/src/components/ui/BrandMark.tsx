import { brand } from "@/lib/brand";

/** The platform's logo. Always shown beside the name, so screen readers skip it. */
export function BrandMark({ size = 24 }: { readonly size?: number }) {
  return (
    <svg className="brand-mark" width={size} height={size} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
      <rect width="24" height="24" rx="6" fill="var(--workspace-mark)" />
      {brand.mark.map((path) => <path key={path} d={path} fill="#fff" />)}
    </svg>
  );
}
