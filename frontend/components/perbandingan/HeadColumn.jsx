import { Feather } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, Text, View } from "react-native";
import { StatusPill } from "@/components/StatusPill";
import { styles } from "@/components/perbandingan/styles";
import { colors } from "@/constants/theme";
import { formatMeetingDate, PLATFORM_LABEL } from "@/lib/format";

const PLATFORM_ACCENT = {
  google_meet: colors.success,
  zoom: colors.info,
  upload: colors.gold,
};

function MeetingName({ m }) {
  return (
    <View style={styles.nameRow}>
      <Text style={styles.pickText}>{m.title}</Text>
      <Text style={[styles.platformLabel, styles.datePill]}>
        {m.date}, {m.time}
      </Text>
    </View>
  );
}

function MeetingPicker({ meetings, value, onChange, label }) {
  const [open, setOpen] = useState(false);
  const selected = meetings.find((m) => m.id === value);

  return (
    <View style={styles.pickCard}>
      <Pressable style={styles.pickRow} onPress={() => setOpen(!open)} accessibilityRole="button" aria-expanded={open}>
        <View style={styles.pickBadge}>
          <Text style={styles.pickBadgeLabel}>{label.slice(-1)}</Text>
        </View>
        <View style={styles.pickBody}>
          <Text style={styles.colLabel}>{label}</Text>
          {selected ? <MeetingName m={selected} /> : <Text style={styles.pickText}>Pilih rapat...</Text>}
        </View>
        <View style={styles.chevron}>
          <Feather name={open ? "chevron-up" : "chevron-down"} size={16} color={colors.goldDeep} />
        </View>
      </Pressable>
      {open && (
        <ScrollView style={styles.menu}>
          {meetings.map((m) => (
            <Pressable
              key={m.id}
              style={({ hovered }) => [styles.option, hovered && styles.optionHover, m.id === value && styles.optionOn]}
              onPress={() => {
                onChange(m.id);
                setOpen(false);
              }}
            >
              <MeetingName m={m} />
            </Pressable>
          ))}
        </ScrollView>
      )}
    </View>
  );
}

export function HeadColumn({ state, meetingId, allMeetings, excludeId, onPick, label }) {
  const picker = <MeetingPicker meetings={allMeetings.filter((m) => m.id !== excludeId)} value={meetingId} onChange={onPick} label={label} />;

  const column = [styles.col, { zIndex: label.endsWith("A") ? 2 : 1 }];

  if (state.status !== "done") {
    return (
      <View style={column}>
        {picker}
        {state.status === "loading" && (
          <View style={styles.stateBox}>
            <ActivityIndicator color={colors.gold} />
          </View>
        )}
        {state.status === "error" && <Text style={styles.stateText}>Gagal memuat rapat ini.</Text>}
      </View>
    );
  }

  const meeting = state.data;
  const { date, time } = formatMeetingDate(meeting.created_at);

  return (
    <View style={column}>
      {picker}
      <View style={[styles.headCard, { borderTopColor: PLATFORM_ACCENT[meeting.platform] || colors.border }]}>
        <View style={styles.headTop}>
          <StatusPill status={meeting.status} />
          <Text style={styles.platformLabel}>{PLATFORM_LABEL[meeting.platform] || meeting.platform}</Text>
        </View>
        <Text style={styles.meetingTitle} numberOfLines={2}>
          {meeting.title}
        </Text>
        <View style={styles.metaRow}>
          <View style={styles.metaItem}>
            <Feather name="calendar" size={12} color={colors.inkFaint} />
            <Text style={styles.metaText}>
              {date}, {time}
            </Text>
          </View>
          {meeting.duration_minutes != null && (
            <View style={styles.metaItem}>
              <Feather name="clock" size={12} color={colors.inkFaint} />
              <Text style={styles.metaText}>{meeting.duration_minutes} mnt</Text>
            </View>
          )}
          {meeting.estimated_participants != null && (
            <View style={styles.metaItem}>
              <Feather name="users" size={12} color={colors.inkFaint} />
              <Text style={styles.metaText}>~{meeting.estimated_participants} peserta</Text>
            </View>
          )}
        </View>
        <Pressable style={styles.detailButton} onPress={() => router.push(`/rapat/${meeting.id}`)}>
          <Text style={styles.detailButtonLabel}>Lihat Detail</Text>
          <Feather name="chevron-right" size={13} color={colors.inkSoft} />
        </Pressable>
      </View>
    </View>
  );
}
