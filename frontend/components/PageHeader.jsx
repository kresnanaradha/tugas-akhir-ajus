import { Link } from "expo-router";
import { Fragment } from "react";
import { StyleSheet, Text, View } from "react-native";

import { colors, headerCard, spacing, type } from "@/constants/theme";
import { useAuth } from "@/lib/auth-context";
import { useIsMobile } from "@/lib/use-is-mobile";

export function PageHeader({ here, parent, action, children }) {
  const { user } = useAuth();
  const isMobile = useIsMobile();
  const home = user?.role === "super_admin" ? ["Statistik", "/admin"] : ["Dashboard", "/dashboard"];

  return (
    <View style={styles.header}>
      <View style={styles.text}>{children}</View>
      <View style={[styles.side, isMobile && { alignItems: "flex-start" }]}>
        <View style={styles.crumbs}>
          {[home[0] !== here && home, parent].filter(Boolean).map(([label, href]) => (
            <Fragment key={href}>
              <Link href={href} style={styles.link}>{label}</Link>
              <Text style={styles.dot}>•</Text>
            </Fragment>
          ))}
          <Text style={styles.here}>{here}</Text>
        </View>
        {action}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  header: { ...headerCard, flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "flex-start", gap: spacing.md },
  text: { flex: 1, minWidth: 240 },
  side: { alignItems: "flex-end", gap: spacing.sm },
  crumbs: { flexDirection: "row", flexWrap: "wrap", alignItems: "center", gap: spacing.sm },
  link: { ...type.body, color: colors.inkSoft },
  dot: { ...type.body, color: colors.inkFaint },
  here: { ...type.body, fontWeight: "700", color: colors.goldDeep },
});
