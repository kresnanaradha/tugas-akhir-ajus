import { Feather } from "@expo/vector-icons";
import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View, useWindowDimensions } from "react-native";

import { PageHeader } from "@/components/PageHeader";
import { card as cardStyle, colors, radius, shadow, spacing, type } from "@/constants/theme";
import { cancelPendingCheckout, cancelSubscription, getBillingStatus, getSavedCard, getTransactions, startCheckout } from "@/lib/api";
import { ConfirmModal } from "@/components/ConfirmModal";
import { XenditForm } from "@/components/XenditForm";

const PLANS = [
  { key: "free", name: "Free", icon: "user", price: "Gratis", note: "selamanya", tagline: "Untuk eksplorasi sendiri." },
  { key: "pro", name: "Pro", icon: "zap", price: "99rb", note: "per pengguna", tagline: "Untuk individu yang rutin rapat.", highlighted: true },
  { key: "team", name: "Team", icon: "users", price: "299rb", note: "untuk seluruh team", tagline: "Untuk tim yang berbagi hasil rapat." },
];

const ROWS = [
  [["5 rapat per bulan", "Rapat tanpa batas", "Rapat tanpa batas"]],
  [["60 menit AI per minggu", "AI tanpa batas", "AI tanpa batas"]],
  [["1 pengguna", "1 pengguna", "Anggota tanpa batas"]],
  ["Transkrip & ringkasan otomatis"],
  ["Editor transkrip & video"],
  ["Knowledge Base", 1],
  ["Berbagi rapat dengan team", 2],
  ["Peran & laporan team", 2],
];

const STATUS_LABEL = {
  active: null,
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
  const [pendingPlan, setPendingPlan] = useState(null);
  const [actionError, setActionError] = useState("");
  const [confirmDowngradeOpen, setConfirmDowngradeOpen] = useState(false);
  const [confirmProOpen, setConfirmProOpen] = useState(false);
  const [sdkKey, setSdkKey] = useState(null);
  const router = useRouter();
  const sempit = useWindowDimensions().width < 1100;

  function loadStatus() {
    getBillingStatus()
      .then(setSubscription)
      .catch((e) => setLoadError(e.message || "Gagal memuat status langganan"));
  }

  async function dropPendingCheckout() {
    try {
      setSubscription(await cancelPendingCheckout());
    } catch (e) {
      setActionError(e.message || "Gagal membatalkan checkout");
    }
  }

  useEffect(loadStatus, []);
  useEffect(() => {
    getTransactions().then(setTransactions).catch(() => {});
    getSavedCard().then((r) => setCard(r.card)).catch(() => {});
  }, []);

  async function handleUpgrade(plan) {
    setPendingPlan(plan);
    setActionError("");
    try {
      const { components_sdk_key } = await startCheckout(plan);
      setSdkKey(components_sdk_key);
    } catch (e) {
      setActionError(e.message || "Gagal memulai checkout");
    }
    setPendingPlan(null);
  }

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

  const inherited = !!subscription?.inherited_from_team;
  const overdue = subscription?.status === "past_due" && subscription.plan !== "free";
  const currentPlan = inherited || overdue || subscription?.status === "active" ? subscription.plan : "free";
  const hasPending = subscription?.status === "pending" || !!subscription?.pending_plan;
  const statusNote = subscription ? STATUS_LABEL[subscription.status] || (hasPending ? STATUS_LABEL.pending : null) : null;
  const scheduledCancel = subscription?.status === "active" && subscription?.cancel_at_period_end;
  const periodEndLabel = subscription?.current_period_end ? tanggal(subscription.current_period_end) : null;
  const next = !scheduledCancel && subscription?.next_plan !== currentPlan ? subscription?.next_plan : null;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
      <View style={styles.content}>
        <PageHeader here="Billing">
          <Text style={styles.title}>Billing</Text>
          <Text style={styles.description}>Paket langganan dan pembayaran.</Text>
        </PageHeader>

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

        {!!next && (
          <View style={styles.noticeBox}>
            <Feather name="calendar" size={14} color={colors.inkFaint} />
            <Text style={styles.noticeText}>
              Paket Team tetap berjalan sampai <Text style={{ fontWeight: "700" }}>{periodEndLabel}</Text>, setelah itu
              pindah ke Pro dan team terkunci. Tagihan Pro baru dimulai pada tanggal tersebut.
            </Text>
          </View>
        )}

        <View style={[styles.planRow, sempit && { flexDirection: "column" }]}>
          {PLANS.map((plan, n) => {
            const isCurrent = plan.key === currentPlan;
            const isLoadingThis = pendingPlan === plan.key;
            const toPro = plan.key === "pro" && currentPlan === "team" && !overdue;
            const stay = plan.key === "team" && !!next;
            const locked = (isCurrent && !stay && !overdue) || (toPro && (inherited || !!next));
            const label =
              toPro && inherited ? "Sudah termasuk di Team"
              : toPro && next ? `Mulai ${periodEndLabel}`
              : toPro || (plan.key === "pro" && currentPlan === "team") ? "Pindah ke Pro"
              : stay ? "Tetap di Team"
              : isCurrent && overdue ? "Bayar Lagi"
              : isCurrent ? "Paket Saat Ini"
              : `Upgrade ke ${plan.name}`;
            return (
              <View key={plan.key} style={[styles.planCard, !sempit && { flex: 1 }, plan.highlighted && styles.planCardHighlighted]}>
                <View style={styles.planTop}>
                  <View style={[styles.planIconWrap, { width: 48, height: 48 }]}>
                    <Feather name={plan.icon} size={22} color={colors.goldDeep} />
                  </View>
                  {plan.highlighted && (
                    <View style={styles.popularBadge}>
                      <Text style={styles.popularBadgeLabel}>Paling Populer</Text>
                    </View>
                  )}
                </View>
                <View style={styles.planHeading}>
                  <Text style={styles.planName}>{plan.name}</Text>
                  <Text style={[styles.planTagline, !sempit && { minHeight: 34 }]}>{plan.tagline}</Text>
                </View>

                <View>
                  <View style={styles.priceRow}>
                    {plan.key !== "free" && <Text style={styles.priceCurrency}>Rp</Text>}
                    <Text style={styles.price}>{plan.price}</Text>
                    {plan.key !== "free" && <Text style={styles.pricePer}>/bulan</Text>}
                  </View>
                  <Text style={styles.priceNote}>{plan.note}</Text>
                </View>

                <View style={styles.featureList}>
                  {ROWS.map(([label, from = 0], i) => (
                    <View key={i} style={styles.featureRow}>
                      <View style={[styles.featureCheck, n < from && { backgroundColor: "transparent" }]}>
                        <Feather name={n < from ? "x" : "check"} size={12} color={n < from ? colors.inkFaint : colors.goldDeep} />
                      </View>
                      <Text style={[styles.featureLabel, n < from && { color: colors.inkFaint }]}>
                        {Array.isArray(label) ? label[n] : label}
                      </Text>
                    </View>
                  ))}
                </View>

                {plan.key === "free" ? (
                  <>
                  <Pressable
                    style={[styles.planButton, (isCurrent || scheduledCancel || inherited || overdue) && styles.planButtonCurrent]}
                    disabled={isCurrent || scheduledCancel || inherited || overdue || pendingPlan === "cancel"}
                    onPress={() => setConfirmDowngradeOpen(true)}
                  >
                    {pendingPlan === "cancel" ? (
                      <ActivityIndicator size="small" color={colors.inkFaint} />
                    ) : (
                      <Text style={[styles.planButtonLabel, (isCurrent || scheduledCancel || inherited || overdue) && styles.planButtonLabelCurrent]}>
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
                      locked && styles.planButtonCurrent,
                    ]}
                    disabled={locked || !!pendingPlan || !!sdkKey}
                    onPress={() => (toPro ? setConfirmProOpen(true) : handleUpgrade(plan.key))}
                  >
                    {isLoadingThis ? (
                      <ActivityIndicator size="small" color={colors.ink} />
                    ) : (
                      <Text
                        style={[
                          styles.planButtonLabel,
                          plan.highlighted && styles.planButtonLabelHighlighted,
                          locked && styles.planButtonLabelCurrent,
                        ]}
                      >
                        {label}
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
      <ConfirmModal
        visible={confirmProOpen}
        title="Pindah ke Pro?"
        body={`Paket Team tetap berjalan sampai ${periodEndLabel}. Setelah itu paket Anda jadi Pro, team terkunci, dan anggota turun ke Free. Hari ini tidak ada tagihan, tetapi Anda diminta mengisi kartu.`}
        confirmLabel="Ya, Pindah"
        onCancel={() => setConfirmProOpen(false)}
        onConfirm={() => {
          setConfirmProOpen(false);
          handleUpgrade("pro");
        }}
      />
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { alignItems: "center", paddingVertical: spacing.lg, paddingHorizontal: spacing.lg },
  content: { gap: spacing.sm, width: "100%" },
  title: { ...type.h1, fontSize: 24, color: colors.ink },
  description: { ...type.body, color: colors.inkSoft, marginTop: 2 },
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

  planRow: { flexDirection: "row", gap: spacing.md, alignItems: "stretch" },
  planCard: {
    ...cardStyle,
    padding: spacing.lg,
    gap: spacing.md,
  },
  planCardHighlighted: { borderColor: colors.gold, borderWidth: 2 },
  planTop: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  popularBadge: {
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
  planTagline: { ...type.small, lineHeight: 17, color: colors.inkFaint },

  priceRow: { flexDirection: "row", alignItems: "flex-start", gap: 4 },
  priceCurrency: { ...type.bodyMedium, fontWeight: "700", color: colors.ink, marginTop: 8 },
  price: { ...type.display, fontSize: 44, lineHeight: 52, color: colors.ink },
  pricePer: { ...type.body, color: colors.inkSoft, alignSelf: "flex-end", marginBottom: 9 },
  priceNote: { ...type.small, color: colors.inkFaint },

  featureList: { gap: spacing.sm, flex: 1, borderTopWidth: 1, borderTopColor: colors.border, paddingTop: spacing.md },
  featureCheck: { width: 18, height: 18, borderRadius: 9, backgroundColor: colors.goldSoft, alignItems: "center", justifyContent: "center" },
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
