import { documents } from "@/i18n/messages/documents";

/** Ready questions most shops answer; the question text is what the rule is saved under. */
export const rulePresets = ["cityDelivery", "countryDelivery", "payment", "returns", "sizing", "address", "warranty"] as const;
export type RulePreset = (typeof rulePresets)[number];

/** A saved rule belongs to a ready card when its question is that card's title in any of the app's languages. */
export function presetOf(question: string): RulePreset | null {
  const text = question.trim();
  return rulePresets.find((preset) => (["en", "ru", "kk"] as const).some((locale) => documents[locale].knows.rules.presets[preset].question === text)) ?? null;
}

/** How many of the ready questions have an answer. */
export function answeredPresets(questions: readonly string[]): number {
  return new Set(questions.map(presetOf).filter(Boolean)).size;
}
