import { Stack } from "expo-router";
import { StatusBar } from "expo-status-bar";

import { useEffect } from "react";

import { FONT_FAMILY } from "@/constants/theme";
import { AuthProvider } from "@/lib/auth-context";

function useInterFont() {
  useEffect(() => {
    if (typeof document === "undefined" || document.getElementById("notulis-font")) return;
    const link = document.createElement("link");
    link.id = "notulis-font";
    link.rel = "stylesheet";
    link.href = "https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap";
    document.head.appendChild(link);
    const style = document.head.appendChild(document.createElement("style"));
    style.textContent = `
      [data-testid="page"] > div { scrollbar-gutter: stable; animation: masuk .25s ease-out; }
      @keyframes masuk { from { opacity: 0; transform: translateY(8px); } }
      a, [tabindex="0"], [data-testid="label"] { transition: background-color .15s, opacity .15s; }
      [data-testid^="sidebar"] { transition: width .2s ease; }
      [data-testid="sidebar-mini"] { width: 72px !important; overflow-x: hidden !important; }
      [data-testid="sidebar-mini"] * { white-space: nowrap !important; }
      [data-testid="sidebar-mini"]:is(:hover, :has(:focus-visible)) { width: 208px !important; }
      [data-testid="sidebar-mini"]:not(:hover, :has(:focus-visible)) [data-testid="label"] { opacity: 0; }
      @media (prefers-reduced-motion: reduce) { * { animation: none !important; transition: none !important; } }
    `;
    document.body.style.fontFamily = FONT_FAMILY;
    document.body.style.webkitFontSmoothing = "antialiased";
  }, []);
}

export default function RootLayout() {
  useInterFont();
  return (
    <AuthProvider>
      <StatusBar style="dark" />
      <Stack screenOptions={{ headerShown: false }}>
        <Stack.Screen name="index" />
        <Stack.Screen name="login" />
        <Stack.Screen name="(app)" />
      </Stack>
    </AuthProvider>
  );
}
