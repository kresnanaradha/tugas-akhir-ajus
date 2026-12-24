import { Feather } from "@expo/vector-icons";
import { Link, useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Text, View } from "react-native";

import { colors, radius, spacing, type } from "@/constants/theme";
import { getMeeting, listMeetings } from "@/lib/api";
import { formatMeetingDate } from "@/lib/format";
import { useAuth } from "@/lib/auth-context";
import { InsightBanner } from "@/components/InsightBanner";
import { MeetingRow } from "@/components/MeetingRow";
import { StatCard } from "@/components/StatCard";

function greetingWord() {
  const hour = new Date().getHours();
  if (hour < 11) return "pagi";
  if (hour < 15) return "siang";
  if (hour < 19) return "sore";
  return "malam";
}

const firstName = (name) => (name || "").split(" ").find((word) => !/^(i|ni)$/i.test(word)) || "";

const QUICK_ACTIONS = [
  { icon: "video", label: "Rapat Baru", note: "Bot join otomatis", href: "/rapat/baru" },
  { icon: "upload", label: "Upload", note: "Transkripsi file lama", href: "/rapat/upload" },
  { icon: "shuffle", label: "Bandingkan Rapat", note: "AI side-by-side", href: "/perbandingan" },
  { icon: "search", label: "Knowledge Base", note: "Tanya dari rapat", href: "/knowledge-base" },
  { icon: "bar-chart-2", label: "Laporan", note: "Statistik dan PDF", href: "/laporan" },
];

const TIPS = [
  "Sebut nama saat memberi tugas, misalnya “Asti, tolong rapikan daftar harga”. Notulis akan mencatatnya sebagai tugas Asti.",
  "Ucapkan tenggatnya. Kata seperti “besok sore” atau “hari Jumat” ikut tercatat di action item.",
  "Bicara bergantian saat rapat. Dua suara sekaligus bisa membuat kata hilang dari transkrip.",
  "Beri nama rapat sesuai topiknya, supaya mudah dicari lagi.",
];

function buildInsight(meeting, summary) {
  const text = summary?.short_summary || summary?.executive_summary?.split("\n")[0];
  if (!text) return { label: "Tips rapat", text: TIPS[new Date().getDate() % TIPS.length] };
  const open = (summary.action_items || []).filter((a) => !a.done).length;
  return {
    label: "Insight AI",
    text: text.length > 420 ? `${text.slice(0, 420).trim()}...` : text,
    note: [meeting.title, open && `${open} action item belum selesai`].filter(Boolean).join(" · "),
    href: `/rapat/${meeting.id}`,
  };
}

export default function DashboardScreen() {
  const router = useRouter();
  const [insight, setInsight] = useState(null);
  const { user } = useAuth();
  const [meetingsStatus, setMeetingsStatus] = useState("loading");
  const [meetings, setMeetings] = useState([]);

  useEffect(() => {
    listMeetings()
      .then((data) => {
        setMeetings(
          data.map((m) => ({
            ...m,
            ...formatMeetingDate(m.created_at),
            isFromTeammate: !!m.user_id && m.user_id !== user?.id,
          }))
        );
        setMeetingsStatus("done");
      })
      .catch(() => setMeetingsStatus("error"));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    if (meetingsStatus !== "done") return;
    const latest = meetings.find((m) => m.status === "completed" && m.recording);
    if (!latest) {
      setInsight(buildInsight({}, null));
      return;
    }
    getMeeting(latest.id)
      .then((m) => setInsight(buildInsight(latest, m.summary)))
      .catch(() => setInsight(buildInsight(latest, null)));
  }, [meetingsStatus]);

  const total = meetings.length;
  const completed = meetings.filter((m) => m.status === "completed").length;
  const failed = meetings.filter((m) => m.status === "failed").length;
  const totalDurationHours = (meetings.reduce((sum, m) => sum + (m.duration_minutes || 0), 0) / 60).toFixed(1);
  const successRate = total > 0 ? `${Math.round((completed / total) * 100)}% sukses` : null;

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
      <View style={styles.content}>
        <InsightBanner
          label={insight?.label || "Insight AI"}
          text={insight?.text || "Memuat..."}
          note={insight?.note}
          onPress={insight?.href && (() => router.push(insight.href))}
        >
          <View style={styles.headerRow}>
            <Text style={styles.greeting}>Selamat {greetingWord()}, {firstName(user?.name)}.</Text>
            <View style={styles.headerActions}>
              <Link href="/rapat/upload" asChild>
                <Pressable style={styles.secondaryButton}>
                  <Feather name="upload" size={14} color={colors.ink} />
                  <Text style={styles.secondaryButtonLabel}>Upload</Text>
                </Pressable>
              </Link>
              <Link href="/rapat/baru" asChild>
                <Pressable style={styles.primaryButton}>
                  <Feather name="plus" size={14} color={colors.ink} />
                  <Text style={styles.primaryButtonLabel}>Mulai Rapat</Text>
                </Pressable>
              </Link>
            </View>
          </View>
        </InsightBanner>
        <View style={styles.statGrid}>
          <StatCard icon="mic" value={String(total)} label="Total Rapat" onPress={() => router.push("/rapat")} />
          <StatCard icon="clock" value={totalDurationHours} unit="jam" label="Total Durasi" />
          <StatCard icon="check-circle" value={String(completed)} label="Selesai Diproses" delta={successRate} deltaColor={colors.goldDeep} />
          <StatCard icon="alert-circle" value={String(failed)} label="Rapat Gagal" deltaColor={colors.danger} onPress={() => router.push("/rapat?f=failed")} />
        </View>

        <View style={styles.mainGrid}>
          <View style={styles.meetingsPanel}>
            <View style={styles.panelHeader}>
              <Text style={styles.panelTitle}>Rapat Terbaru</Text>
              <Link href="/rapat" asChild>
                <Pressable style={styles.panelLinkRow}>
                  <Text style={styles.panelLink}>Lihat semua</Text>
                  <Feather name="chevron-right" size={14} color={colors.info} />
                </Pressable>
              </Link>
            </View>
            <View style={styles.meetingsList}>
              {meetingsStatus === "loading" && (
                <View style={styles.meetingsState}>
                  <ActivityIndicator color={colors.gold} />
                </View>
              )}
              {meetingsStatus === "error" && (
                <View style={styles.meetingsState}>
                  <Text style={styles.meetingsStateText}>Gagal memuat daftar rapat.</Text>
                </View>
              )}
              {meetingsStatus === "done" && meetings.length === 0 && (
                <View style={styles.meetingsState}>
                  <Text style={styles.meetingsStateText}>Belum ada rapat yang direkam.</Text>
                </View>
              )}
              {meetingsStatus === "done" &&
                meetings.slice(0, 5).map((meeting) => <MeetingRow key={meeting.id} meeting={meeting} />)}
            </View>
          </View>

          <View style={styles.sidePanel}>
            <View style={styles.panelHeader}>
              <Text style={styles.panelTitle}>Aksi Cepat</Text>
            </View>
            <View style={styles.actionList}>
              {QUICK_ACTIONS.map((action) => (
                <Link key={action.label} href={action.href} asChild>
                  <Pressable style={styles.actionRow}>
                    <View style={styles.actionIcon}>
                      <Feather name={action.icon} size={15} color={colors.ink} />
                    </View>
                    <View style={{ flex: 1 }}>
                      <Text style={styles.actionLabel}>{action.label}</Text>
                      <Text style={styles.actionNote}>{action.note}</Text>
                    </View>
                    <Feather name="chevron-right" size={14} color={colors.inkFaint} />
                  </Pressable>
                </Link>
              ))}
            </View>
          </View>
        </View>
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { alignItems: "center", paddingVertical: spacing.lg, paddingHorizontal: spacing.lg },
  content: { gap: spacing.md, width: "100%" },

  headerRow: { flexDirection: "row", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: spacing.md },
  greeting: { ...type.h1, fontSize: 24, color: colors.ink, flexShrink: 1 },
  headerActions: { flexDirection: "row", gap: spacing.sm },

  secondaryButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 7,
    borderWidth: 1,
    borderColor: colors.border,
    backgroundColor: colors.surface,
    paddingVertical: 8,
    paddingHorizontal: spacing.md,
    borderRadius: radius.sm,
  },
  secondaryButtonLabel: { ...type.bodyMedium, color: colors.ink },
  primaryButton: {
    flexDirection: "row",
    alignItems: "center",
    gap: 7,
    backgroundColor: colors.gold,
    paddingVertical: 10,
    paddingHorizontal: spacing.lg,
    borderRadius: radius.sm,
  },
  primaryButtonLabel: { ...type.bodyMedium, fontWeight: "700", color: colors.ink },

  statGrid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },

  mainGrid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },

  meetingsPanel: {
    flex: 2.4,
    minWidth: 280,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: "hidden",
  },
  panelHeader: {
    flexDirection: "row",
    justifyContent: "space-between",
    alignItems: "center",
    paddingHorizontal: spacing.lg,
    height: 46,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
  },
  panelTitle: { ...type.eyebrow, color: colors.inkFaint, textTransform: "uppercase" },
  panelLinkRow: { flexDirection: "row", alignItems: "center", gap: 2 },
  panelLink: { ...type.small, color: colors.info, fontWeight: "600" },
  meetingsList: {},
  meetingsState: { padding: spacing.xl, alignItems: "center" },
  meetingsStateText: { ...type.body, color: colors.inkFaint },

  sidePanel: {
    flex: 1,
    minWidth: 280,
    backgroundColor: colors.surface,
    borderRadius: radius.md,
    borderWidth: 1,
    borderColor: colors.border,
    overflow: "hidden",
  },
  actionList: { flexGrow: 1 },
  actionRow: {
    flexGrow: 1,
    paddingHorizontal: spacing.lg,
    borderBottomWidth: 1,
    borderBottomColor: colors.border,
    flexDirection: "row",
    alignItems: "center",
    gap: spacing.md,
    paddingVertical: spacing.sm,
  },
  actionIcon: {
    width: 34,
    height: 34,
    borderRadius: radius.sm,
    backgroundColor: colors.surfaceSunken,
    alignItems: "center",
    justifyContent: "center",
  },
  actionLabel: { ...type.bodyMedium, color: colors.ink },
  actionNote: { ...type.small, color: colors.inkFaint },
});
