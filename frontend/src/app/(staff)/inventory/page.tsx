import { redirect } from "next/navigation";
import { stockRedirect } from "@/features/integration/adapters";

/** Stock is part of "Products and stock" now; old links keep working. */
export default async function InventoryPage({ searchParams }: { readonly searchParams: Promise<Record<string, string | string[] | undefined>> }) {
  redirect(stockRedirect(await searchParams));
}
