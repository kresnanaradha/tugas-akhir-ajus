import { Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { card, colors, spacing, type } from "@/constants/theme";
import { useIsMobile } from "@/lib/use-is-mobile";

export function InsightBanner({ label, text, note, onPress, children }) {
  const isMobile = useIsMobile();
  const today = new Date();
  const part = (options) => new Intl.DateTimeFormat("id-ID", options).format(today);

  return (
    <View style={[styles.card, isMobile && styles.stack]}>
      <View style={[styles.date, isMobile && styles.dateMobile]}>
        <Text style={styles.weekday}>{part({ weekday: "long" })}</Text>
        <Text style={[styles.day, isMobile && styles.dayMobile]}>{part({ day: "numeric" })}</Text>
        <Text style={styles.month}>{part({ month: "long" })}</Text>
        {isMobile ? null : <View style={styles.bar} />}
      </View>
      <View style={[styles.main, !isMobile && { flex: 1 }]}>
        {children}
        <View style={styles.quoteRow}>
          <Text style={styles.quote}>“</Text>
          <Text style={styles.label}>{label}</Text>
        </View>
        <Text style={styles.text}>{text}</Text>
        {onPress ? (
          <View style={styles.footer}>
            <Text style={styles.note}>{note}</Text>
            <Pressable style={styles.link} onPress={onPress} accessibilityRole="link">
              <Text style={styles.linkLabel}>Buka rapat</Text>
              <Feather name="arrow-right" size={14} color={colors.ink} />
            </Pressable>
          </View>
        ) : null}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: { ...card, flexDirection: "row", overflow: "hidden" },
  stack: { flexDirection: "column" },
  date: { width: 150, backgroundColor: colors.goldTint, padding: spacing.xl },
  dateMobile: { width: "100%", flexDirection: "row", alignItems: "baseline", gap: spacing.sm, paddingVertical: spacing.md, paddingHorizontal: spacing.lg },
  weekday: { ...type.bodyMedium, color: colors.goldDeep },
  day: { ...type.stat, fontSize: 72, lineHeight: 80, color: colors.ink },
  dayMobile: { fontSize: 28, lineHeight: 34 },
  month: { ...type.body, color: colors.ink },
  bar: { width: 28, height: 4, backgroundColor: colors.gold, marginTop: "auto" },
  main: { padding: spacing.xl, gap: spacing.sm },
  quoteRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm, marginTop: spacing.sm },
  quote: { fontSize: 54, lineHeight: 54, height: 30, color: colors.gold },
  label: { ...type.eyebrow, color: colors.goldDeep, textTransform: "uppercase" },
  text: { ...type.h2, fontSize: 21, lineHeight: 33, fontWeight: "500", color: colors.ink, maxWidth: 880 },
  footer: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: spacing.sm, marginTop: spacing.sm },
  note: { ...type.small, color: colors.inkSoft },
  link: { flexDirection: "row", alignItems: "center", gap: 6 },
  linkLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
});
