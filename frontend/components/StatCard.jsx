import { Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, shadow, spacing, type } from "@/constants/theme";

// angka panjang (mis. "Rp 299.000") mengecil sesuai panjangnya, supaya tidak terpotong jadi "Rp 2..."
function valueSize(text) {
  const n = String(text).length;
  return n <= 7 ? 34 : n <= 9 ? 30 : n <= 11 ? 26 : n <= 13 ? 20 : 17;
}

// onPress opsional: kartu yang bisa diklik (mis. Rapat Gagal membuka daftar yang sudah difilter)
export function StatCard({ icon, value, label, delta, deltaColor = colors.inkFaint, style, onPress }) {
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
      </Text>
      <Text style={styles.label}>{label}</Text>
      {delta ? <Text style={[styles.delta, { color: deltaColor }]}>{delta}</Text> : null}
    </Wrapper>
  );
}

const styles = StyleSheet.create({
  card: {
    flex: 1,
    // tanpa minimum, kartu yang diperas di kolom sempit memecah angka seperti "Rp 99.000" di tengah digit alih-alih barisnya yang membungkus
    minWidth: 150,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    paddingVertical: spacing.lg,
    paddingHorizontal: spacing.lg,
    gap: 4,
    justifyContent: "center", // kartu yang diregangkan setinggi tetangga yang lebih tinggi tetap menaruh teksnya di tengah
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
  cardWithIcon: { justifyContent: "flex-start" }, // ikon antar kartu tetap sejajar walau ada yang punya baris delta
  value: { ...type.stat, fontSize: 34, lineHeight: 40, color: colors.ink, fontVariant: ["tabular-nums"] },
  label: { ...type.small, color: colors.inkSoft },
  delta: { ...type.small, fontWeight: "600", marginTop: 2 },
});
