import { Feather } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, type } from "@/constants/theme";

const CHECKS = [
  "Tautan rapat benar dan masih berlaku",
  "Rapat sudah dimulai saat bot bergabung",
  'Host menerima "Notulis Bot" dari ruang tunggu',
];

// Rapat yang gagal tanpa menghasilkan rekaman: jelaskan apa yang terjadi dan apa yang bisa dilakukan.
export function FailedCard({ meeting, reason }) {
  const router = useRouter();
  const upload = meeting.platform === "upload";

  return (
    <View style={styles.card}>
      <View style={styles.iconCircle}>
        <Feather name={upload ? "upload-cloud" : "video-off"} size={28} color={colors.danger} />
      </View>
      <Text style={styles.title}>{upload ? "Unggahan ini gagal" : "Rapat ini gagal direkam"}</Text>
      <Text style={styles.body}>
        {upload
          ? "Berkasnya tidak tersimpan, jadi tidak ada yang bisa diringkas. Coba unggah sekali lagi."
          : "Bot gagal bergabung atau terhenti, jadi tidak ada rekaman yang bisa diringkas."}
      </Text>
      {!!reason && <Text style={styles.reason}>{reason}</Text>}

      {!upload && (
        <View style={styles.checkList}>
          <Text style={styles.checkTitle}>Periksa sebelum mencoba lagi</Text>
          {CHECKS.map((text) => (
            <View key={text} style={styles.checkRow}>
              <Feather name="check-circle" size={15} color={colors.goldDeep} />
              <Text style={styles.checkText}>{text}</Text>
            </View>
          ))}
        </View>
      )}

      <Pressable
        style={styles.button}
        onPress={() => router.push(upload ? "/rapat/upload" : { pathname: "/rapat/baru", params: { ulang: meeting.id } })}
      >
        <Feather name="refresh-cw" size={14} color={colors.ink} />
        <Text style={styles.buttonLabel}>{upload ? "Unggah Ulang" : "Coba Rekam Lagi"}</Text>
      </Pressable>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    paddingVertical: spacing.xxl,
    paddingHorizontal: spacing.lg,
    alignItems: "center",
    gap: spacing.md,
  },
  iconCircle: {
    width: 64,
    height: 64,
    borderRadius: 32,
    backgroundColor: colors.dangerSoft,
    alignItems: "center",
    justifyContent: "center",
  },
  title: { ...type.h2, color: colors.ink, textAlign: "center" },
  body: { ...type.body, color: colors.inkSoft, textAlign: "center", maxWidth: 440, lineHeight: 21 },
  reason: {
    ...type.small,
    color: colors.danger,
    backgroundColor: colors.dangerSoft,
    borderRadius: radius.sm,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.md,
    maxWidth: 440,
  },
  checkList: {
    alignSelf: "stretch",
    maxWidth: 440,
    width: "100%",
    marginHorizontal: "auto",
    backgroundColor: colors.surfaceSunken,
    borderRadius: radius.sm,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  checkTitle: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
  checkRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  checkText: { ...type.body, color: colors.inkSoft, flex: 1 },
  button: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.sm,
    backgroundColor: colors.gold,
    borderRadius: radius.pill,
    paddingVertical: spacing.sm,
    paddingHorizontal: spacing.xl,
  },
  buttonLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
});
