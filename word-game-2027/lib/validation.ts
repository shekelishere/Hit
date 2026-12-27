// Shared by the forms and the API, so both reject the same input.

export const PASSWORD_MIN = 6;
const PASSWORD_MAX = 200;
const NAME = /^[\p{L}\p{M}][\p{L}\p{M} '"-]{0,29}$/u;
const WORD = /^[\p{L}\p{M}\p{N}][\p{L}\p{M}\p{N} '"-]{0,24}$/u;

export function clean(value: unknown): string {
  if (typeof value !== "string") return "";
  return value
    .normalize("NFC")
    .replace(/[\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]/g, "") // invisible direction marks
    .replace(/[׳’‘`´]/g, "'")
    .replace(/[״”“]/g, '"')
    .replace(/[־–—]/g, "-")
    .replace(/\s+/g, " ")
    .trim();
}

/** The owner may go by a first name alone. */
export function fullName(first: string, last: string): string {
  return `${first} ${last}`.trim();
}

export function nameKey(first: string, last: string): string {
  return fullName(clean(first), clean(last)).toLowerCase();
}

export type FieldErrors = Partial<Record<"firstName" | "lastName" | "password" | "word", string>>;

export function validateName(input: { firstName: string; lastName: string }): FieldErrors {
  const errors: FieldErrors = {};
  if (!clean(input.firstName)) errors.firstName = "צריך למלא שם";
  else if (!NAME.test(clean(input.firstName))) errors.firstName = "עד 30 תווים, אותיות בלבד";
  if (!clean(input.lastName)) errors.lastName = "צריך למלא שם משפחה";
  else if (!NAME.test(clean(input.lastName))) errors.lastName = "עד 30 תווים, אותיות בלבד";
  return errors;
}

/** Signing in works without a last name, because the owner may not have one. */
export function validateCredentials(
  input: { firstName: string; lastName: string; password: string },
  signingIn: boolean,
): FieldErrors {
  const errors = validateName(input);
  if (signingIn && !clean(input.lastName)) delete errors.lastName;
  if (!input.password) errors.password = "צריך למלא סיסמה";
  else if (input.password.length < PASSWORD_MIN) errors.password = `לפחות ${PASSWORD_MIN} תווים`;
  else if (input.password.length > PASSWORD_MAX) errors.password = `עד ${PASSWORD_MAX} תווים`;
  return errors;
}

export function validateWord(word: string): string | null {
  if (!clean(word)) return "צריך למלא מילה";
  if (!WORD.test(clean(word))) return "עד 25 תווים, אותיות ומספרים בלבד";
  return null;
}
