import { Redirect, Slot, usePathname } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";

import { card, colors, spacing } from "@/constants/theme";
import { Sidebar } from "@/components/Sidebar";
import { TopBar } from "@/components/TopBar";
import { useAuth } from "@/lib/auth-context";
import { useIsMobile } from "@/lib/use-is-mobile";

const ADMIN_PATHS = ["/admin", "/bot", "/pengguna", "/pengaturan"];

export default function AppLayout() {
  const { status, user } = useAuth();
  const pathname = usePathname();
  const isMobile = useIsMobile();
  const [menuOpen, setMenuOpen] = useState(false);
  const [mini, setMini] = useState(() => globalThis.localStorage?.getItem("mini") === "1");
  const toggleMini = () => {
    localStorage.setItem("mini", mini ? "0" : "1");
    setMini(!mini);
  };
  useEffect(() => setMenuOpen(false), [pathname]);

  if (status === "loading") {
    return (
      <View style={[styles.root, { alignItems: "center", justifyContent: "center" }]}>
        <ActivityIndicator color={colors.gold} />
      </View>
    );
  }
  if (status === "anonymous") {
    if (/^\/(rapat|team\/gabung)\//.test(pathname)) sessionStorage.setItem("next", pathname);
    return <Redirect href="/login" />;
  }
  if (user?.role === "super_admin" && !ADMIN_PATHS.some((p) => pathname === p || pathname.startsWith(p + "/"))) {
    return <Redirect href="/admin" />;
  }

  const framed = !["/dashboard", "/knowledge-base", "/rapat/baru", "/rapat/upload"].includes(pathname);

  return (
    <View style={styles.root}>
      {!isMobile && (
        <View style={styles.slot}>
          <Sidebar testID={mini ? "sidebar-mini" : "sidebar"} style={styles.sidebarCard} />
        </View>
      )}
      {isMobile && menuOpen && (
        <>
          <Pressable style={styles.backdrop} onPress={() => setMenuOpen(false)} />
          <View style={styles.drawer}>
            <Sidebar />
          </View>
        </>
      )}
      <View style={styles.content}>
        <TopBar onMenu={isMobile ? () => setMenuOpen(true) : undefined} onToggle={isMobile ? undefined : toggleMini} style={!isMobile && [styles.topCard, !framed && styles.topUnframed]} />
        <View style={[styles.body, framed && (isMobile ? styles.bodyMobile : styles.bodyCard)]} testID="page">
          <Slot />
        </View>
      </View>
    </View>
  );
}

const scrollbarWidth = () => {
  if (typeof document === "undefined") return 0;
  const el = document.body.appendChild(document.createElement("div"));
  el.style.overflow = "scroll";
  const width = el.offsetWidth - el.clientWidth;
  el.remove();
  return width;
};

const styles = StyleSheet.create({
  slot: { width: 208 + spacing.md },
  sidebarCard: { ...card, flex: 1, margin: spacing.md, marginRight: 0, overflow: "auto" },
  topCard: { ...card, marginTop: spacing.md, marginLeft: spacing.lg, marginRight: spacing.lg },
  bodyCard: { ...card, margin: spacing.md, marginLeft: spacing.lg, marginRight: spacing.lg, overflow: "hidden" },
  bodyMobile: { ...card, margin: spacing.sm, overflow: "hidden" },
  topUnframed: { marginRight: spacing.lg + scrollbarWidth() },
  root: { flex: 1, flexDirection: "row", backgroundColor: colors.bg },
  content: { flex: 1, minWidth: 0 },
  body: { flex: 1 },
  backdrop: { position: "fixed", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.35)", zIndex: 60 },
  drawer: { position: "fixed", top: 0, bottom: 0, left: 0, flexDirection: "row", zIndex: 61, overflow: "auto" },
});
