import { Feather } from "@expo/vector-icons";
import { Pressable, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, type } from "@/constants/theme";

export function LockScreen({ popup, title, body, label, onPress, linkLabel, onLink }) {
  const content = (
    <View style={[styles.wrap, popup && styles.card]}>
      <View style={styles.icon}>
        <Feather name="lock" size={24} color={colors.goldDeep} />
      </View>
      <Text style={styles.title}>{title}</Text>
      <Text style={styles.body}>{body}</Text>
      <Pressable style={styles.button} onPress={onPress}>
        <Text style={styles.buttonLabel}>{label}</Text>
      </Pressable>
      {!!linkLabel && (
        <Pressable onPress={onLink}>
          <Text style={styles.link}>{linkLabel}</Text>
        </Pressable>
      )}
    </View>
  );
  return popup ? <View style={styles.overlay}>{content}</View> : content;
}

const styles = StyleSheet.create({
  wrap: { width: "100%", maxWidth: 560, alignSelf: "center", alignItems: "center", gap: spacing.md, paddingVertical: spacing.xxl },
  icon: { width: 56, height: 56, borderRadius: 28, backgroundColor: colors.goldSoft, alignItems: "center", justifyContent: "center" },
  title: { ...type.h1, fontSize: 24, color: colors.ink, textAlign: "center", marginTop: 4 },
  body: { ...type.body, color: colors.inkSoft, textAlign: "center", marginTop: 2 },
  button: { backgroundColor: colors.gold, paddingVertical: 9, paddingHorizontal: spacing.lg, borderRadius: radius.sm },
  buttonLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
  link: { ...type.small, fontWeight: "700", color: colors.goldDeep },
  overlay: { position: "absolute", top: 0, right: 0, bottom: 0, left: 0, backgroundColor: "rgba(0,0,0,0.55)", alignItems: "center", justifyContent: "center", padding: spacing.lg },
  card: { maxWidth: 480, backgroundColor: colors.surface, borderRadius: radius.md, paddingHorizontal: spacing.xl, paddingVertical: spacing.xl },
});
