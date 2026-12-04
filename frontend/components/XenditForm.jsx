import { useEffect, useRef, useState } from "react";
import { ActivityIndicator, Modal, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";
import { XenditComponents } from "xendit-components-web";

import { colors, radius, spacing, type } from "@/constants/theme";

// Form bayar Xendit sebagai pop-up di halaman sendiri. `sdkKey` dari POST /billing/checkout. Hasil akhirnya tetap
// datang lewat webhook, event di sini hanya mengatur tampilan
export function XenditForm({ sdkKey, onDone, onCancel }) {
  const [box, setBox] = useState(null); // elemen tujuan; baru ada setelah Modal selesai dipasang
  const sdk = useRef(null);
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [action, setAction] = useState(false); // verifikasi (3D Secure) milik Xendit sedang tampil
  const [error, setError] = useState("");

  useEffect(() => {
    if (!box) return;
    const fail = () => setError("Form pembayaran gagal dimuat. Tutup lalu coba lagi.");
    let c;
    try {
      c = new XenditComponents({ componentsSdkKey: sdkKey }); // melempar error kalau kuncinya salah format
      sdk.current = c;
      c.addEventListener("submission-ready", () => setReady(true));
      c.addEventListener("submission-not-ready", () => setReady(false));
      c.addEventListener("submission-begin", () => setBusy(true));
      c.addEventListener("submission-end", () => setBusy(false));
      c.addEventListener("action-begin", () => setAction(true));
      c.addEventListener("action-end", () => setAction(false));
      c.addEventListener("session-complete", onDone);
      c.addEventListener("session-expired-or-canceled", onCancel);
      c.addEventListener("fatal-error", fail);
      box.replaceChildren(c.createChannelPickerComponent());
    } catch {
      fail();
    }
    return () => c?.destroy?.();
  }, [sdkKey, box]);

  return (
    <Modal visible transparent animationType="fade" onRequestClose={onCancel}>
      {/* pop-up kita ada di lapisan lebih atas dari jendela verifikasi Xendit: disembunyikan (bukan dilepas, supaya
          sesi SDK tetap hidup) selama verifikasi berjalan */}
      <View style={[styles.overlay, action && styles.overlayHidden]}>
        <ScrollView style={styles.scroll} contentContainerStyle={styles.card}>
          <Text style={styles.title}>Pilih metode pembayaran</Text>
          <View ref={setBox} />
          {!!error && <Text style={styles.error}>{error}</Text>}
          <View style={styles.actions}>
            <Pressable style={styles.cancel} onPress={onCancel}>
              <Text style={styles.cancelLabel}>Batal</Text>
            </Pressable>
            <Pressable style={[styles.pay, !ready && styles.payOff]} disabled={!ready || busy} onPress={() => sdk.current.submit()}>
              {busy ? <ActivityIndicator size="small" color={colors.ink} /> : <Text style={styles.payLabel}>Bayar</Text>}
            </Pressable>
          </View>
        </ScrollView>
      </View>
    </Modal>
  );
}

const styles = StyleSheet.create({
  overlay: { flex: 1, backgroundColor: "rgba(27,31,43,0.45)", alignItems: "center", justifyContent: "center", padding: spacing.lg },
  overlayHidden: { opacity: 0, pointerEvents: "none" },
  scroll: { maxWidth: 480, width: "100%", maxHeight: "90%", flexGrow: 0, backgroundColor: colors.surface, borderRadius: radius.md },
  card: {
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
