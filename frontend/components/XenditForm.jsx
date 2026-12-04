import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Pressable, StyleSheet, Text, View } from "react-native";
import { XenditComponents } from "xendit-components-web";

import { colors, radius, spacing, type } from "@/constants/theme";

// Form bayar Xendit yang tampil di halaman sendiri. `sdkKey` dari POST /billing/checkout. Hasil akhirnya tetap
// datang lewat webhook, event di sini hanya mengatur tampilan
export function XenditForm({ sdkKey, onDone, onCancel }) {
  const box = useRef(null);
  const sdk = useRef(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    const c = new XenditComponents({ componentsSdkKey: sdkKey });
    sdk.current = c;
    c.addEventListener("submission-ready", () => setReady(true));
    c.addEventListener("submission-not-ready", () => setReady(false));
    c.addEventListener("submission-begin", () => setBusy(true));
    c.addEventListener("submission-end", () => setBusy(false));
    c.addEventListener("session-complete", onDone);
    c.addEventListener("session-expired-or-canceled", onCancel);
    c.addEventListener("fatal-error", () => setError("Form pembayaran gagal dimuat. Tutup lalu coba lagi."));
    box.current.replaceChildren(c.createChannelPickerComponent());
    return () => c.destroy?.();
  }, [sdkKey]);

  return (
    <View style={styles.card}>
      <Text style={styles.title}>Pilih metode pembayaran</Text>
      <View ref={box} />
      {!!error && <Text style={styles.error}>{error}</Text>}
      <View style={styles.actions}>
        <Pressable style={styles.cancel} onPress={onCancel}>
          <Text style={styles.cancelLabel}>Batal</Text>
        </Pressable>
        <Pressable style={[styles.pay, !ready && styles.payOff]} disabled={!ready || busy} onPress={() => sdk.current.submit()}>
          {busy ? <ActivityIndicator size="small" color={colors.ink} /> : <Text style={styles.payLabel}>Bayar</Text>}
        </Pressable>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  card: {
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
  },
  title: { ...type.h2, color: colors.ink },
  error: { ...type.small, color: colors.danger },
  actions: { flexDirection: "row", justifyContent: "flex-end", gap: spacing.sm },
  cancel: { borderWidth: 1, borderColor: colors.border, borderRadius: radius.sm, paddingVertical: 10, paddingHorizontal: spacing.lg },
  cancelLabel: { ...type.bodyMedium, color: colors.ink },
  pay: { backgroundColor: colors.gold, borderRadius: radius.sm, paddingVertical: 10, paddingHorizontal: spacing.xl, minWidth: 90, alignItems: "center" },
  payOff: { opacity: 0.5 },
  payLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
});
