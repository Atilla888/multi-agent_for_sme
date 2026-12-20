import { renderToStaticMarkup } from "react-dom/server";
import { describe, expect, it } from "vitest";
import { withLocale } from "@/test/intl";
import { getAgentRunsScreen, getAuditScreen, getSettingsScreen } from "./adapters/fixtureAdapter";
import { AgentRunsScreen } from "./components/AgentRunsScreen";
import { AuditScreen } from "./components/AuditScreen";
import { SettingsScreen } from "./components/SettingsScreen";

const technical = ["RUN-", "AUD-", "corr-", "ORD-", "У вас нет доступа", "владельцы и администраторы", "Пример данных", "Asia/"];

describe("Settings", () => {
  it("shows only the profile, the time zone and the interface language", () => {
    const ru = withLocale("ru", () => renderToStaticMarkup(<SettingsScreen model={getSettingsScreen()} profile={<p>profile-card</p>} />));
    expect(ru).toContain("<h1>Настройки</h1>");
    expect(ru).toContain("profile-card");
    expect(ru).toContain("Часовой пояс");
    expect(ru).toContain("Алматы (UTC+5)");
    expect(ru).toContain("Язык интерфейса");
    expect(ru).toContain("Русский");
    for (const gone of [...technical, "Версия настроек", "Возобновление приостановленных", "Доступ", "Администратор платформы", "Сохранить изменения", "ничего не сохраняется", "<input", "disabled"]) expect(ru).not.toContain(gone);
  });

  it("speaks English and Kazakh", () => {
    expect(renderToStaticMarkup(<SettingsScreen model={getSettingsScreen()} />)).toContain("Almaty (UTC+5)");
    const kk = withLocale("kk", () => renderToStaticMarkup(<SettingsScreen model={getSettingsScreen()} />));
    expect(kk).toContain("Уақыт белдеуі");
    expect(kk).toContain("Қазақша");
  });
});

describe("Activity log and AI activity", () => {
  it.each([
    ["Журнал действий", () => <AuditScreen model={getAuditScreen()} />],
    ["Действия ИИ", () => <AgentRunsScreen model={getAgentRunsScreen()} />],
  ] as const)("%s shows a calm coming-soon line, no access wall and no sample records", (title, screen) => {
    const ru = withLocale("ru", () => renderToStaticMarkup(screen()));
    expect(ru).toContain(`<h1>${title}</h1>`);
    expect(ru).toContain("Скоро здесь появится история действий ассистента и сотрудников.");
    for (const text of technical) expect(ru).not.toContain(text);
    const kk = withLocale("kk", () => renderToStaticMarkup(screen()));
    expect(kk).toContain("Жақында мұнда");
    expect(renderToStaticMarkup(screen())).toContain("Soon you will see here");
  });
});
