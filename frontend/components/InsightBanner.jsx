import { Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, type } from "@/constants/theme";

// items: [{ task, who }] tampil sebagai kartu sendiri di kanan (pindah ke bawah kalau layarnya sempit)
export function InsightBanner({ eyebrow, headline, detail, items, more, ctaLabel, onPressCta }) {
  return (
    <View style={styles.banner}>
      <View style={styles.ring1} />
      <View style={styles.ring2} />
      <View style={styles.intro}>
        <Text style={styles.eyebrow}>{eyebrow}</Text>
        <Text style={styles.headline}>{headline}</Text>
        <Text style={styles.detail}>{detail}</Text>
        <Pressable style={styles.cta} onPress={onPressCta}>
          <Text style={styles.ctaLabel}>{ctaLabel}</Text>
          <Text style={styles.ctaArrow}>↗</Text>
        </Pressable>
      </View>
      {items?.length ? (
        <View style={styles.items}>
          {items.map((item, i) => (
            <View key={i} style={styles.item}>
              <Feather name="square" size={15} color={colors.goldDeep} />
              <Text style={styles.task}>{item.task}</Text>
              {item.who ? <Text style={styles.who}>{item.who}</Text> : null}
            </View>
          ))}
          {more ? <Text style={styles.more}>dan {more} lainnya</Text> : null}
        </View>
      ) : null}
    </View>
  );
}

const styles = StyleSheet.create({
  banner: {
    backgroundColor: colors.gold,
    borderRadius: radius.lg,
    padding: spacing.xl,
    flexDirection: "row",
    flexWrap: "wrap",
    alignItems: "center",
    gap: spacing.xl,
    overflow: "hidden",
    position: "relative",
  },
  ring1: {
    position: "absolute",
    right: -20,
    top: -30,
    width: 130,
    height: 130,
    borderRadius: 65,
    borderWidth: 1,
    borderColor: "rgba(27,31,43,0.15)",
  },
  ring2: {
    position: "absolute",
    right: 30,
    top: 30,
    width: 70,
    height: 70,
    borderRadius: 35,
    backgroundColor: "rgba(27,31,43,0.08)",
  },
  intro: { flex: 1, minWidth: 260, gap: 6 },
  eyebrow: { ...type.eyebrow, color: colors.goldDeep, textTransform: "uppercase" },
  headline: { ...type.h1, color: colors.ink, marginTop: 6, maxWidth: 460 },
  detail: { ...type.body, color: colors.inkSoft, marginTop: 2, maxWidth: 460 },
  items: { flex: 1.5, minWidth: 280, gap: spacing.sm },
  item: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    backgroundColor: colors.surface,
    borderRadius: radius.sm,
    paddingVertical: 10,
    paddingHorizontal: spacing.md,
  },
  task: { ...type.body, color: colors.ink, flex: 1 },
  who: {
    ...type.small,
    color: colors.goldDeep,
    fontWeight: "600",
    backgroundColor: colors.goldSoft,
    borderRadius: radius.pill,
    paddingVertical: 2,
    paddingHorizontal: 10,
  },
  more: { ...type.small, color: colors.ink, fontWeight: "600" },
  cta: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    backgroundColor: colors.ink,
    alignSelf: "flex-start",
    paddingVertical: 10,
    paddingHorizontal: 16,
    borderRadius: radius.sm,
    marginTop: spacing.md,
  },
  ctaLabel: { ...type.bodyMedium, color: colors.white },
  ctaArrow: { color: colors.white, fontSize: 13 },
});
