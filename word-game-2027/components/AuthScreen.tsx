"use client";

import { useRef, useState, type FormEvent } from "react";
import { validateCredentials, PASSWORD_MIN, type FieldErrors } from "@/lib/validation";
import { api, ApiError } from "./api";

type Mode = "sign-up" | "sign-in";
type Field = "firstName" | "lastName" | "password";

const LABELS: Record<Field, string> = { firstName: "שם", lastName: "שם משפחה (לא חובה)", password: "סיסמה" };

export function AuthScreen({ open, onDone }: { open: boolean; onDone: () => Promise<unknown> }) {
  const [mode, setMode] = useState<Mode>(open ? "sign-up" : "sign-in");
  const [values, setValues] = useState({ firstName: "", lastName: "", password: "" });
  const [errors, setErrors] = useState<FieldErrors>({});
  const [message, setMessage] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [pending, setPending] = useState(false);
  const form = useRef<HTMLFormElement>(null);

  const signingUp = mode === "sign-up";

  function switchTo(next: Mode) {
    setMode(next);
    setErrors({});
    setMessage("");
  }

  function check(field: Field) {
    if (values[field]) setErrors((all) => ({ ...all, [field]: validateCredentials(values)[field] }));
  }

  async function submit(event: FormEvent) {
    event.preventDefault();
    const found = validateCredentials(values);
    setErrors(found);
    setMessage("");
    const first = (Object.keys(LABELS) as Field[]).find((field) => found[field]);
    if (first) {
      form.current?.querySelector<HTMLInputElement>(`[name=${first}]`)?.focus();
      return;
    }
    setPending(true);
    try {
      await api(`auth/${mode}`, "POST", values);
      await onDone();
    } catch (error) {
      if (!(error instanceof ApiError)) throw error;
      setErrors(error.fields);
      setMessage(error.message);
      setPending(false);
    }
  }

  const hints: Record<Field, string> = {
    firstName: "",
    lastName: signingUp ? "" : "רק אם נרשמת איתו",
    password: signingUp ? `לפחות ${PASSWORD_MIN} תווים. בלעדיה אי אפשר להיכנס שוב` : "",
  };

  const field = (name: Field) => (
    <div className="field">
      <label htmlFor={name}>{LABELS[name]}</label>
      <input
        id={name}
        name={name}
        value={values[name]}
        type={name === "password" && !showPassword ? "password" : "text"}
        autoComplete={
          name === "firstName"
            ? "given-name"
            : name === "lastName"
              ? "family-name"
              : signingUp
                ? "new-password"
                : "current-password"
        }
        aria-invalid={Boolean(errors[name])}
        aria-describedby={`${name}-note`}
        onChange={(event) => {
          setValues({ ...values, [name]: event.target.value });
          setErrors({ ...errors, [name]: undefined });
        }}
        onBlur={() => check(name)}
      />
      {name === "password" && (
        <button
          type="button"
          className="field-toggle"
          aria-pressed={showPassword}
          onClick={() => setShowPassword(!showPassword)}
        >
          {showPassword ? "להסתיר" : "להציג"}
        </button>
      )}
      <p id={`${name}-note`} className={errors[name] ? "field-note is-error" : "field-note"}>
        {errors[name] ?? hints[name]}
      </p>
    </div>
  );

  return (
    <section className="card">
      <div className="switch" role="group" aria-label="כניסה למשחק">
        <button type="button" aria-pressed={signingUp} onClick={() => switchTo("sign-up")}>
          הרשמה
        </button>
        <button type="button" aria-pressed={!signingUp} onClick={() => switchTo("sign-in")}>
          התחברות
        </button>
      </div>
      {signingUp && !open ? (
        <div className="closed-note">
          <h2>המשחק כבר התחיל</h2>
          <p>אי אפשר להצטרף עכשיו. מי שכבר קיבל מילה יכול להתחבר ולראות אותה.</p>
        </div>
      ) : (
        <form ref={form} onSubmit={submit} noValidate>
          <div className="field-pair">
            {field("firstName")}
            {field("lastName")}
          </div>
          {field("password")}
          <p className="form-message" role="alert">
            {message}
          </p>
          <button className="button" disabled={pending}>
            {signingUp ? (pending ? "נרשמים…" : "להירשם למשחק") : pending ? "מתחברים…" : "להתחבר"}
          </button>
        </form>
      )}
    </section>
  );
}
