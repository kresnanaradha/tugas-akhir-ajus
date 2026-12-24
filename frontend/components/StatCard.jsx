import { Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, shadow, spacing, type } from "@/constants/theme";

function valueSize(text) {
  const n = String(text).length;
  return n <= 5 ? 32 : n <= 9 ? 22 : n <= 13 ? 18 : 16;
}

export function StatCard({ icon, value, unit, label, delta, deltaColor = colors.inkFaint, style, onPress }) {
  const size = valueSize(value);
  const Wrapper = onPress ? Pressable : View;
  return (
    <Wrapper style={[styles.card, icon && styles.cardWithIcon, style]} onPress={onPress}>
      {icon ? (
        <View style={styles.icon}>
          <Feather name={icon} size={16} color={colors.goldDeep} />
        </View>
      ) : null}
      <Text style={[styles.value, { fontSize: size, lineHeight: Math.round(size * 1.18) }]} numberOfLines={1} ellipsizeMode="tail">
        {value}
        {unit ? <Text style={styles.unit}> {unit}</Text> : null}
      </Text>
      <Text style={styles.label}>{label}</Text>
      {delta ? <Text style={[styles.delta, { color: deltaColor }]}>{delta}</Text> : null}
    </Wrapper>
  );
}

const styles = StyleSheet.create({
  card: {
    flex: 1,
    minWidth: 130,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingVertical: spacing.lg,
    paddingHorizontal: spacing.md,
    gap: 4,
    justifyContent: "center",
    ...shadow.card,
  },
  icon: {
    width: 34,
    height: 34,
    borderRadius: radius.sm,
    backgroundColor: colors.goldSoft,
    alignItems: "center",
    justifyContent: "center",
    marginBottom: spacing.xs,
  },
  cardWithIcon: { justifyContent: "flex-start" },
  value: { ...type.stat, fontSize: 34, lineHeight: 40, color: colors.ink, fontVariant: ["tabular-nums"] },
  unit: { ...type.bodyMedium, color: colors.inkSoft },
  label: { ...type.small, color: colors.inkSoft },
  delta: { ...type.small, fontWeight: "600", marginTop: 2 },
});
