import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, api } from "@/api/client";

export interface TurnstileRenderOptions {
  sitekey: string;
  theme?: "light" | "dark" | "auto";
  callback: (token: string) => void;
  "error-callback"?: (errorCode?: string) => void;
  "expired-callback"?: () => void;
  "timeout-callback"?: () => void;
}

declare global {
  interface Window {
    turnstile?: {
      render: (el: HTMLElement, opts: TurnstileRenderOptions) => string;
      remove?: (widgetId: string) => void;
    };
  }
}

export type TurnstileStatus = "idle" | "loading" | "ready" | "verifying" | "error";

const TURNSTILE_SCRIPT_SRC =
  "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
const SCRIPT_POLL_MS = 100;
const SCRIPT_TIMEOUT_MS = 15_000;

/** True when a simulator/sandbox API error indicates the X-Sim-Session needs fresh Turnstile auth. */
export function isSessionResetError(err: unknown): boolean {
  if (!(err instanceof ApiError)) return false;
  if (err.status === 401 || err.status === 403) return true;
  if (err.status === 429 && /turn limit|re-verify|captcha/i.test(err.detail)) return true;
  return false;
}

export function useTurnstileGate(
  enabled: boolean,
  onVerified: (sessionToken: string) => void,
) {
  const turnstileRef = useRef<HTMLDivElement>(null);
  const onVerifiedRef = useRef(onVerified);
  onVerifiedRef.current = onVerified;

  const [status, setStatus] = useState<TurnstileStatus>("idle");
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [retryNonce, setRetryNonce] = useState(0);

  const siteKey = ((import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined) ?? "").trim();

  const retry = useCallback(() => {
    setErrorMessage(null);
    setStatus("loading");
    setRetryNonce((n) => n + 1);
  }, []);

  useEffect(() => {
    if (!enabled) {
      setStatus("idle");
      setErrorMessage(null);
      return;
    }
    if (!siteKey) {
      setStatus("error");
      setErrorMessage("Verification widget key is not configured (VITE_TURNSTILE_SITE_KEY).");
      return;
    }

    let cancelled = false;
    let rendered = false;
    let widgetId: string | undefined;
    let pollTimer: number | undefined;
    let timeoutTimer: number | undefined;

    setStatus("loading");
    setErrorMessage(null);

    const stopTimers = () => {
      if (pollTimer !== undefined) {
        window.clearInterval(pollTimer);
        pollTimer = undefined;
      }
      if (timeoutTimer !== undefined) {
        window.clearTimeout(timeoutTimer);
        timeoutTimer = undefined;
      }
    };

    const mountWidget = () => {
      if (cancelled || rendered || !turnstileRef.current || !window.turnstile) return false;
      rendered = true;
      stopTimers();
      turnstileRef.current.innerHTML = "";
      try {
        widgetId = window.turnstile.render(turnstileRef.current, {
          sitekey: siteKey,
          theme: "dark",
          callback: (token: string) => {
            if (cancelled) return;
            setStatus("verifying");
            setErrorMessage(null);
            void api
              .verifyCaptcha(token)
              .then((res) => {
                if (cancelled) return;
                setStatus("idle");
                onVerifiedRef.current(res.session_token);
              })
              .catch((err: unknown) => {
                if (cancelled) return;
                setStatus("error");
                setErrorMessage(
                  err instanceof ApiError
                    ? err.detail
                    : "Turnstile verification failed. Please retry.",
                );
              });
          },
          "error-callback": (code?: string) => {
            if (cancelled) return;
            setStatus("error");
            const suffix = code ? ` (code ${code})` : "";
            setErrorMessage(
              `Verification widget error${suffix}. Check ad-blocker or domain settings and retry.`,
            );
          },
          "expired-callback": () => {
            if (cancelled) return;
            setStatus("error");
            setErrorMessage("Verification expired — click Retry verification below.");
          },
          "timeout-callback": () => {
            if (cancelled) return;
            setStatus("error");
            setErrorMessage("Verification timed out — click Retry verification below.");
          },
        });
        setStatus("ready");
      } catch {
        setStatus("error");
        setErrorMessage("Could not initialize verification widget. Please retry.");
      }
      return true;
    };

    if (!mountWidget()) {
      const existing = document.querySelector<HTMLScriptElement>(
        'script[src*="challenges.cloudflare.com/turnstile"]',
      );
      const handleLoad = () => {
        mountWidget();
      };
      const handleScriptError = () => {
        if (cancelled || rendered) return;
        stopTimers();
        setStatus("error");
        setErrorMessage("Could not load Cloudflare Turnstile (check ad-blocker or network).");
      };

      if (existing) {
        existing.addEventListener("load", handleLoad, { once: true });
        existing.addEventListener("error", handleScriptError, { once: true });
      } else {
        const script = document.createElement("script");
        script.src = TURNSTILE_SCRIPT_SRC;
        script.async = true;
        script.defer = true;
        script.addEventListener("load", handleLoad, { once: true });
        script.addEventListener("error", handleScriptError, { once: true });
        document.head.appendChild(script);
      }

      // Poll briefly in case the existing script already loaded before listeners attached
      pollTimer = window.setInterval(() => {
        mountWidget();
      }, SCRIPT_POLL_MS);

      timeoutTimer = window.setTimeout(() => {
        if (cancelled || rendered) return;
        stopTimers();
        setStatus("error");
        setErrorMessage(
          "Verification widget took too long to load. Check ad-blocker or click Retry.",
        );
      }, SCRIPT_TIMEOUT_MS);
    }

    return () => {
      cancelled = true;
      stopTimers();
      if (widgetId && window.turnstile?.remove) {
        try {
          window.turnstile.remove(widgetId);
        } catch {
          // ignore teardown errors from third-party script
        }
      }
    };
  }, [enabled, siteKey, retryNonce]);

  return { turnstileRef, status, errorMessage, retry };
}
