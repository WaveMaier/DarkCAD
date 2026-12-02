// Session bootstrap. The gateway issues a session only to the window the desktop shell opened:
// the shell passes a secret in the URL fragment ("#secret=<value>"). This module takes it once
// when it loads, keeps it in memory only and removes it from the address bar. The secret is sent
// on the session request and nowhere else.

const SESSION_PATH = "/api/v1/session";
const SECRET_HEADER = "X-DarkCAD-App-Secret";
const SECRET_FRAGMENT = /^#secret=(.+)$/;

const secret = takeSecret();

function takeSecret(): string | null {
  if (typeof window === "undefined") return null;
  const value = SECRET_FRAGMENT.exec(window.location.hash)?.[1] ?? null;
  if (value !== null) {
    const { pathname, search } = window.location;
    window.history.replaceState(window.history.state, "", `${pathname}${search}`);
  }
  return value;
}

/** Asks the gateway for the session (its cookie). Rejects when the gateway refuses or is not there. */
export async function openSession(): Promise<void> {
  const response = await fetch(SESSION_PATH, {
    method: "GET",
    credentials: "same-origin",
    cache: "no-store",
    headers: secret === null ? undefined : { [SECRET_HEADER]: secret },
  });
  if (!response.ok) throw new Error(`SESSION_HTTP_${response.status}`);
}
