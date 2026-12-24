import { Feather } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { colors, radius, shadow, spacing, type } from "@/constants/theme";
import { cancelPendingCheckout, cancelSubscription, getBillingStatus, getSavedCard, getTransactions, startCheckout } from "@/lib/api";
import { ConfirmModal } from "@/components/ConfirmModal";
import { XenditForm } from "@/components/XenditForm";

// harga dari PLAN_PRICES di app.py (yang ditagih checkout), batasnya mengikuti billing_store.PLAN_LIMITS. Jaga tetap sama
const PLANS = [
  {
    key: "free",
    name: "Free",
    icon: "user",
    price: "Rp0",
    billing: "selamanya",
    tagline: "Untuk eksplorasi sendiri.",
    features: [
      "Maks. 5 rapat / bulan",
      "Rekaman tanpa batas, 60 menit / minggu diproses AI",
      "Transkripsi & ringkasan AI otomatis",
      "1 pengguna",
    ],
  },
  {
    key: "pro",
    name: "Pro",
    icon: "zap",
    price: "Rp99rb",
    billing: "/ bulan / pengguna",
    tagline: "Untuk individu yang rutin rapat.",
    features: [
      "Rapat & durasi rekaman tanpa batas",
      "Video + transkrip tersinkron, editor transkrip",
      "Knowledge Base pencarian semantik",
      "1 pengguna",
    ],
    highlighted: true,
  },
  {
    key: "team",
    name: "Team",
    icon: "users",
    price: "Rp299rb",
    billing: "/ bulan, tanpa batas anggota",
    tagline: "Untuk tim yang berbagi hasil rapat.",
    features: ["Semua fitur Pro", "Multi-pengguna, peran Admin & Member", "Laporan aktivitas tim"],
  },
];

const STATUS_LABEL = {
  active: null, // tidak ada yang perlu ditambahkan - lencana paket sudah cukup
  pending: "Menunggu konfirmasi pembayaran...",
  past_due: "Pembayaran terakhir gagal. Tekan tombol paket di bawah untuk membayar lagi, bisa dengan kartu lain.",
  canceled: null,
};

const rupiah = (n) => new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 }).format(n || 0);
const tanggal = (iso) => new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "long", year: "numeric" }).format(new Date(iso));

export default function BillingScreen() {
  const [subscription, setSubscription] = useState(null);
  const [transactions, setTransactions] = useState([]);
  const [card, setCard] = useState(null);
  const [loadError, setLoadError] = useState("");
  const [pendingPlan, setPendingPlan] = useState(null); // tombol paket mana yang sedang diklik
  const [actionError, setActionError] = useState("");
  const [confirmDowngradeOpen, setConfirmDowngradeOpen] = useState(false);
  const [sdkKey, setSdkKey] = useState(null); // ada isinya = form bayar sedang terbuka
  const router = useRouter();

  function loadStatus() {
    getBillingStatus()
      .then(setSubscription)
      .catch((e) => setLoadError(e.message || "Gagal memuat status langganan"));
  }

  // checkout yang menunggu (form ditutup, atau sisa dari sebelumnya): buang daripada "menunggu" selamanya
  async function dropPendingCheckout() {
    try {
      setSubscription(await cancelPendingCheckout());
    } catch (e) {
      setActionError(e.message || "Gagal membatalkan checkout");
    }
  }

  useEffect(loadStatus, []);
  // riwayat hanya pelengkap: kalau gagal dimuat, daftarnya cukup kosong
  useEffect(() => {
    getTransactions().then(setTransactions).catch(() => {});
    getSavedCard().then((r) => setCard(r.card)).catch(() => {});
  }, []);

  async function handleUpgrade(plan) {
    setPendingPlan(plan);
    setActionError("");
    try {
      const { components_sdk_key } = await startCheckout(plan);
      setSdkKey(components_sdk_key); // form bayar Xendit tampil di bawah kartu paket
    } catch (e) {
      setActionError(e.message || "Gagal memulai checkout");
    }
    setPendingPlan(null);
  }

  // form ditutup tanpa bayar: buang checkout yang menunggu
  function closeForm() {
    setSdkKey(null);
    dropPendingCheckout();
  }

  async function handleCancel() {
    setConfirmDowngradeOpen(false);
    setPendingPlan("cancel");
    setActionError("");
    try {
      const fresh = await cancelSubscription();
      setSubscription(fresh);
    } catch (e) {
      setActionError(e.message || "Gagal membatalkan langganan");
    } finally {
      setPendingPlan(null);
    }
  }

  // hanya langganan "active" yang dihitung sebagai paket itu: "pending" berarti checkout dimulai tapi webhook
  // belum mengonfirmasinya
  // paket Team yang diwarisi dari team berlaku walau baris langganan milik user sendiri masih "pending" (checkout
  // sendiri yang belum dibayar): backend sudah menghitungnya di subscription.plan, jadi jangan ditimpa jadi Free
  const inherited = !!subscription?.inherited_from_team;
  const currentPlan = inherited ? subscription.plan : subscription?.status === "active" ? subscription.plan : "free";
  const hasPending = subscription?.status === "pending" || !!subscription?.pending_plan;
  const statusNote = subscription ? STATUS_LABEL[subscription.status] || (hasPending ? STATUS_LABEL.pending : null) : null;
  // Tagihan sudah berhenti (plan berulang Xendit dinonaktifkan begitu
  // dijadwalkan) - ini murni "kamu tetap punya akses sampai...".
  const scheduledCancel = subscription?.status === "active" && subscription?.cancel_at_period_end;
  const periodEndLabel =
    scheduledCancel && subscription.current_period_end
      ? new Intl.DateTimeFormat("id-ID", { day: "numeric", month: "long", year: "numeric" }).format(
          new Date(subscription.current_period_end)
        )
      : null;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
      <View style={styles.content}>
        <Text style={styles.eyebrow}>MENU</Text>
        <Text style={styles.title}>Billing</Text>
        <Text style={styles.description}>Paket langganan dan pembayaran.</Text>

        <Text style={styles.sectionTitle}>Paket Langganan</Text>
        {!!loadError && <Text style={styles.errorText}>{loadError}</Text>}
        {!!statusNote && (
          <View style={[styles.noticeBox, subscription.status === "past_due" && styles.noticeBoxWarning]}>
            <Feather
              name={subscription.status === "past_due" ? "alert-circle" : "clock"}
              size={14}
              color={subscription.status === "past_due" ? colors.danger : colors.inkFaint}
            />
            <Text style={styles.noticeText}>{statusNote}</Text>
            {hasPending && (
              <Pressable onPress={dropPendingCheckout}>
                <Text style={{ ...type.small, color: colors.goldDeep, fontWeight: "700" }}>Batalkan</Text>
              </Pressable>
            )}
          </View>
        )}
        {inherited && (
          <View style={styles.noticeBox}>
            <Feather name="users" size={14} color={colors.inkFaint} />
            <Text style={styles.noticeText}>
              Anda memakai paket <Text style={{ fontWeight: "700" }}>Team</Text> lewat team Anda. Paket ini berlaku selama
              langganan Team milik pemilik team masih aktif dan Anda masih menjadi anggota.
            </Text>
          </View>
        )}
        {scheduledCancel && (
          <View style={styles.noticeBox}>
            <Feather name="calendar" size={14} color={colors.inkFaint} />
            <Text style={styles.noticeText}>
              Langganan tidak diperpanjang lagi, tetap bisa pakai paket {PLANS.find((p) => p.key === currentPlan)?.name}{" "}
              sampai <Text style={{ fontWeight: "700" }}>{periodEndLabel}</Text>, baru abis itu turun ke Free.
            </Text>
          </View>
        )}

        <View style={styles.planRow}>
          {PLANS.map((plan) => {
            const isCurrent = plan.key === currentPlan;
            const isLoadingThis = pendingPlan === plan.key;
            return (
              <View key={plan.key} style={[styles.planCard, plan.highlighted && styles.planCardHighlighted]}>
                {plan.highlighted && (
                  <View style={styles.popularBadge}>
                    <Text style={styles.popularBadgeLabel}>Paling Populer</Text>
                  </View>
                )}
                <View style={styles.planIconWrap}>
                  <Feather name={plan.icon} size={18} color={colors.goldDeep} />
                </View>
                <View style={styles.planHeading}>
                  <Text style={styles.planName}>{plan.name}</Text>
                  <Text style={styles.planTagline}>{plan.tagline}</Text>
                </View>

                <View style={styles.priceRow}>
                  <Text style={styles.price}>{plan.price}</Text>
                  <Text style={styles.priceBilling}>{plan.billing}</Text>
                </View>

                <View style={styles.featureList}>
                  {plan.features.map((feature) => (
                    <View key={feature} style={styles.featureRow}>
                      <Feather name="check" size={14} color={colors.success} />
                      <Text style={styles.featureLabel}>{feature}</Text>
                    </View>
                  ))}
                </View>

                {plan.key === "free" ? (
                  <>
                  <Pressable
                    style={[styles.planButton, (isCurrent || scheduledCancel || inherited) && styles.planButtonCurrent]}
                    disabled={isCurrent || scheduledCancel || inherited || pendingPlan === "cancel"}
                    onPress={() => setConfirmDowngradeOpen(true)}
                  >
                    {pendingPlan === "cancel" ? (
                      <ActivityIndicator size="small" color={colors.inkFaint} />
                    ) : (
                      <Text style={[styles.planButtonLabel, (isCurrent || scheduledCancel || inherited) && styles.planButtonLabelCurrent]}>
                        {isCurrent ? "Paket Saat Ini" : scheduledCancel ? "Dijadwalkan Turun" : inherited ? "Keluar dari team untuk dapat menurunkan paket" : "Turunkan ke Free"}
                      </Text>
                    )}
                  </Pressable>
                  </>
                ) : (
                  <Pressable
                    style={[
                      styles.planButton,
                      plan.highlighted && styles.planButtonHighlighted,
                      isCurrent && styles.planButtonCurrent,
                    ]}
                    disabled={isCurrent || !!pendingPlan || !!sdkKey}
                    onPress={() => handleUpgrade(plan.key)}
                  >
                    {isLoadingThis ? (
                      <ActivityIndicator size="small" color={colors.ink} />
                    ) : (
                      <Text
                        style={[
                          styles.planButtonLabel,
                          plan.highlighted && styles.planButtonLabelHighlighted,
                          isCurrent && styles.planButtonLabelCurrent,
                        ]}
                      >
                        {isCurrent ? "Paket Saat Ini" : `Upgrade ke ${plan.name}`}
                      </Text>
                    )}
                  </Pressable>
                )}
              </View>
            );
          })}
        </View>
        {!!actionError && <Text style={styles.errorText}>{actionError}</Text>}
        {!!sdkKey && (
          <XenditForm sdkKey={sdkKey} onDone={() => router.push("/checkout-sukses")} onCancel={closeForm} />
        )}

        {!!card && (
          <View style={styles.membersCard}>
            <Text style={styles.historyTitle}>Kartu Tersimpan</Text>
            <View style={styles.savedCardRow}>
              <View style={styles.planIconWrap}>
                <Feather name="credit-card" size={18} color={colors.goldDeep} />
              </View>
              <View style={{ flex: 1, gap: 2 }}>
                <Text style={styles.savedCardNumber}>
                  {card.network} •••• {card.last4}
                </Text>
                <Text style={styles.membersBody}>
                  Berlaku sampai {card.expiry_month}/{card.expiry_year}. Dipakai untuk tagihan bulanan.
                </Text>
              </View>
            </View>
          </View>
        )}

        <View style={styles.membersCard}>
          <Text style={styles.historyTitle}>Riwayat Pembayaran</Text>
          {transactions.length === 0 ? (
            <Text style={styles.membersBody}>Belum ada tagihan.</Text>
          ) : (
            transactions.map((t, i) => (
              <View key={i} style={styles.historyRow}>
                <Text style={styles.historyDate}>{tanggal(t.created_at)}</Text>
                <Text style={styles.historyPlan}>{t.plan === "team" ? "Team" : "Pro"}</Text>
                <Text style={styles.historyAmount}>{rupiah(t.amount)}</Text>
                <Text style={[styles.historyStatus, t.status === "failed" && { color: colors.danger }]}>
                  {t.status === "paid" ? "Berhasil" : "Gagal"}
                </Text>
              </View>
            ))
          )}
        </View>
      </View>

      <ConfirmModal
        visible={confirmDowngradeOpen}
        title="Turunkan ke Free?"
        body="Langganan gak akan diperpanjang lagi, tapi Anda tetap bisa pakai paket ini sampai periode yang sudah dibayar habis bukan langsung berhenti sekarang."
        confirmLabel="Ya, Turunkan"
        onCancel={() => setConfirmDowngradeOpen(false)}
        onConfirm={handleCancel}
      />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { alignItems: "center", paddingVertical: spacing.lg, paddingHorizontal: "5%" },
  content: { gap: spacing.sm, width: "100%" },
  eyebrow: { ...type.eyebrow, color: colors.inkFaint },
  title: { ...type.h1, fontSize: 24, color: colors.ink, marginTop: 4 },
  description: { ...type.body, color: colors.inkSoft, marginTop: 2, marginBottom: spacing.md },
  sectionTitle: { ...type.h2, color: colors.ink, marginBottom: spacing.sm, marginTop: spacing.sm },
  errorText: { ...type.small, color: colors.danger, marginTop: 4 },

  noticeBox: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: colors.surfaceSunken,
    borderRadius: radius.sm,
    padding: spacing.md,
    marginBottom: spacing.md,
  },
  noticeBoxWarning: { backgroundColor: colors.dangerSoft },
  noticeText: { ...type.small, color: colors.inkSoft, flex: 1 },

  planRow: { flexDirection: "row", flexWrap: "wrap", gap: spacing.lg, alignItems: "stretch" },
  planCard: {
    flex: 1,
    minWidth: 260,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.lg,
    gap: spacing.md,
    position: "relative",
    ...shadow.card,
  },
  planCardHighlighted: { borderColor: colors.gold, borderWidth: 2 },
  popularBadge: {
    position: "absolute",
    top: -12,
    left: spacing.xl,
    backgroundColor: colors.gold,
    borderRadius: radius.pill,
    paddingVertical: 3,
    paddingHorizontal: 10,
  },
  popularBadgeLabel: { ...type.small, fontWeight: "700", color: colors.ink },

  planIconWrap: {
    width: 36,
    height: 36,
    borderRadius: radius.sm,
    backgroundColor: colors.goldSoft,
    alignItems: "center",
    justifyContent: "center",
  },
  planHeading: { gap: 2 },
  planName: { ...type.h1, fontSize: 20, color: colors.ink },
  planTagline: { ...type.small, color: colors.inkFaint },

  priceRow: { flexDirection: "row", alignItems: "baseline", gap: 6 },
  price: { ...type.display, fontSize: 26, color: colors.ink },
  priceBilling: { ...type.small, color: colors.inkFaint },

  featureList: { gap: spacing.sm, flex: 1 },
  featureRow: { flexDirection: "row", alignItems: "flex-start", gap: 8 },
  featureLabel: { ...type.body, color: colors.inkSoft, flex: 1, lineHeight: 19 },

  planButton: {
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: 11,
    alignItems: "center",
    justifyContent: "center",
    minHeight: 42,
  },
  planButtonHighlighted: { backgroundColor: colors.gold, borderColor: colors.gold },
  planButtonCurrent: { backgroundColor: colors.surfaceSunken },
  planButtonLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
  planButtonLabelHighlighted: { color: colors.ink },
  planButtonLabelCurrent: { color: colors.inkFaint },

  membersCard: {
    marginTop: spacing.lg,
    backgroundColor: colors.surface,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.md,
    padding: spacing.lg,
    ...shadow.card,
  },
  membersBody: { ...type.body, color: colors.inkFaint, lineHeight: 20 },
  savedCardRow: { flexDirection: "row", alignItems: "center", gap: spacing.md },
  savedCardNumber: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },
  historyTitle: { ...type.h2, color: colors.ink, marginBottom: spacing.sm },
  historyRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    paddingVertical: spacing.sm,
    borderTopWidth: 1,
    borderTopColor: colors.border,
  },
  historyDate: { ...type.body, color: colors.inkSoft, flex: 2 },
  historyPlan: { ...type.body, color: colors.inkSoft, flex: 1 },
  historyAmount: { ...type.bodyMedium, color: colors.ink, flex: 1, textAlign: "right" },
  historyStatus: { ...type.small, fontWeight: "700", color: colors.success, flex: 1, textAlign: "right" },

});
