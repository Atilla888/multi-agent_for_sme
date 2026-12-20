import { redirect } from "next/navigation";

/** Sales forecasting was dropped from the product; old links land on the sales dashboard. */
export default function ForecastsPage(): never {
  redirect("/analytics");
}
