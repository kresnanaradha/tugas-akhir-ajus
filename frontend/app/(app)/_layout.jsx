import { Redirect, Slot, usePathname } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, View } from "react-native";

import { colors } from "@/constants/theme";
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

  return (
    <View style={styles.root}>
      {!isMobile && <Sidebar />}
      {isMobile && menuOpen && (
        <>
          <Pressable style={styles.backdrop} onPress={() => setMenuOpen(false)} />
          <View style={styles.drawer}>
            <Sidebar />
          </View>
        </>
      )}
      <View style={styles.content}>
        <TopBar onMenu={isMobile ? () => setMenuOpen(true) : undefined} />
        <View style={styles.body}>
          <Slot />
        </View>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  root: { flex: 1, flexDirection: "row", backgroundColor: colors.bg },
  content: { flex: 1, minWidth: 0 },
  body: { flex: 1 },
  backdrop: { position: "fixed", top: 0, left: 0, right: 0, bottom: 0, backgroundColor: "rgba(0,0,0,0.35)", zIndex: 60 },
  drawer: { position: "fixed", top: 0, bottom: 0, left: 0, flexDirection: "row", zIndex: 61, overflow: "scroll" },
});
