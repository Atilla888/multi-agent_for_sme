import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it, vi } from "vitest";
import { withLocale } from "@/test/intl";
import { parseBusinessProfile } from "@/services/api/reads";
import { BusinessProfileCard } from "./BusinessProfileCard";
import { profileMessage, profileOutcome, validBusinessName } from "./model";

vi.mock("./actions", () => ({ renameBusinessAction: async () => undefined }));

const profile = parseBusinessProfile({ id: "00000000-0000-4000-8000-000000000001", name: "Ромашка", timezone: "Asia/Almaty", version: 3 });

describe("business profile", () => {
  it("normalises names the way the backend does", () => {
    expect(validBusinessName("  Coffee   Corner ")).toBe("Coffee Corner");
    expect(validBusinessName("   ")).toBeNull();
    expect(validBusinessName("x".repeat(121))).toBeNull();
  });

  it("maps save failures and ignores unknown messages", () => {
    expect(profileOutcome(409)).toBe("stale");
    expect(profileOutcome(403)).toBe("forbidden");
    expect(profileOutcome(503)).toBe("failed");
    expect(profileMessage("saved")).toBe("saved");
    expect(profileMessage("<script>")).toBeNull();
  });

  it("lets an owner edit the real name with its version", () => {
    const markup = renderToStaticMarkup(<BusinessProfileCard model={{ profile, canEdit: true, message: "saved" }} />);
    expect(markup).toContain('value="Ромашка"');
    expect(markup).toContain('name="version" value="3"');
    expect(markup).toContain("Name saved");
    expect(markup).not.toMatch(/<input[^>]*id="business-profile-name"[^>]*disabled/);
  });

  it("keeps the field read-only for operators and in demo mode, in Russian too", () => {
    expect(renderToStaticMarkup(<BusinessProfileCard model={{ profile, canEdit: false, message: null }} />)).toContain("Only the owner can change the business name.");
    const ru = withLocale("ru", () => renderToStaticMarkup(<BusinessProfileCard model={{ profile: null, canEdit: false, message: "stale" }} />));
    expect(ru).toContain("Профиль бизнеса");
    expect(ru).toContain("Кто-то уже изменил название");
  });
});
