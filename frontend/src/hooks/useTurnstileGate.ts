import { useEffect, useRef, useState } from "react";
import { api, getSimSessionToken, setSimSessionToken } from "@/api/client";

declare global {
  interface Window {
    turnstile?: {
      render: (
        el: HTMLElement,
        opts: { sitekey: string; callback: (token: string) => void },
      ) => string;
      remove?: (widgetId: string) => void;
    };
  }
}

export function useTurnstileGate(enabled: boolean, onError: (msg: string) => void) {
  const [captchaReady, setCaptchaReady] = useState(() => Boolean(getSimSessionToken()));
  const turnstileRef = useRef<HTMLDivElement>(null);
  const siteKey = (import.meta.env.VITE_TURNSTILE_SITE_KEY as string | undefined) ?? "";

  useEffect(() => {
    if (!enabled || captchaReady) return;
    if (!siteKey) {
      onError("Verification widget key is not configured (VITE_TURNSTILE_SITE_KEY).");
      return;
    }
    let widgetId: string | undefined;

    const renderWidget = () => {
      if (!turnstileRef.current || !window.turnstile) return;
      widgetId = window.turnstile.render(turnstileRef.current, {
        sitekey: siteKey,
        callback: (token: string) => {
          void api
            .verifyCaptcha(token)
            .then((res) => {
              setSimSessionToken(res.session_token);
              setCaptchaReady(true);
            })
            .catch((err: unknown) => {
              onError(err instanceof Error ? err.message : "Turnstile verification failed.");
            });
        },
      });
    };

    if (window.turnstile) {
      renderWidget();
    } else {
      const existing = document.querySelector<HTMLScriptElement>(
        'script[src*="challenges.cloudflare.com/turnstile"]',
      );
      if (existing) {
        existing.addEventListener("load", renderWidget, { once: true });
      } else {
        const script = document.createElement("script");
        script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit";
        script.async = true;
        script.onload = renderWidget;
        script.onerror = () =>
          onError("Could not load Cloudflare Turnstile (check ad-blocker or network).");
        document.head.appendChild(script);
      }
    }

    return () => {
      if (widgetId && window.turnstile?.remove) window.turnstile.remove(widgetId);
    };
  }, [enabled, captchaReady, siteKey, onError]);

  const resetCaptcha = () => {
    setSimSessionToken(null);
    setCaptchaReady(false);
  };

  return { captchaReady, turnstileRef, resetCaptcha };
}
