import { useRouter } from "expo-router";
import { useEffect, useState } from "react";
import { ActivityIndicator, ScrollView, Text, View } from "react-native";
import { LockScreen } from "@/components/LockScreen";
import { PageHeader } from "@/components/PageHeader";
import { CreateTeamPanel, UpsellPanel } from "@/components/team/CreateTeam";
import { TeamView } from "@/components/team/TeamView";
import { styles } from "@/components/team/styles";
import { colors } from "@/constants/theme";
import { getBillingStatus, getMyTeam } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";

function TeamHeader({ title, count, description }) {
  return (
    <PageHeader here="Team">
      <View style={styles.titleRow}>
        <Text style={styles.title}>{title}</Text>
        {count != null && (
          <View style={styles.countBadge}>
            <Text style={styles.countBadgeLabel}>{count}</Text>
          </View>
        )}
      </View>
      <Text style={styles.description}>{description}</Text>
    </PageHeader>
  );
}

export default function TeamScreen() {
  const { user, updateUser } = useAuth();
  const [status, setStatus] = useState("loading");
  const [teamData, setTeamData] = useState(null);
  const [plan, setPlan] = useState("free");
  const [error, setError] = useState("");
  const [showTeam, setShowTeam] = useState(false);
  const router = useRouter();

  function load() {
    Promise.all([getMyTeam(), getBillingStatus()])
      .then(([team, billing]) => {
        setTeamData(team);
        setPlan(billing.status === "active" ? billing.plan : "free");
        setStatus("done");
      })
      .catch((e) => {
        setError(e.message || "Gagal memuat data team");
        setStatus("error");
      });
  }

  useEffect(load, []);

  function handleCreated(team) {
    setTeamData({ team, members: [{ ...user, team_role: "admin" }] });
    updateUser({ ...user, team_id: team.id, team_role: "admin" });
  }

  const isAdmin = teamData?.members.find((m) => m.id === user?.id)?.team_role === "admin";
  const isOwner = teamData?.team.owner_id === user?.id;

  return (
    <View style={styles.screen}>
      <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
        <View style={styles.content}>
          <TeamHeader
            title="Team"
            count={status === "done" && teamData ? teamData.members.length : null}
            description="Kelola anggota team dan bagikan hasil rapat."
          />

          {status === "loading" && (
            <View style={styles.stateBox}>
              <ActivityIndicator color={colors.gold} />
            </View>
          )}
          {status === "error" && <Text style={styles.errorText}>{error}</Text>}

          {status === "done" && !teamData && plan === "team" && <CreateTeamPanel onCreated={handleCreated} />}
          {status === "done" && !teamData && plan !== "team" && <UpsellPanel />}
          {status === "done" && teamData && (
            <TeamView team={teamData.team} locked={teamData.locked} members={teamData.members} isAdmin={isAdmin} myId={user?.id} onRefresh={load} />
          )}
        </View>
      </ScrollView>
      {teamData?.locked && !showTeam && (
        <LockScreen
          popup
          title="Team sedang terkunci"
          body={
            isOwner
              ? "Paket Team Anda sudah tidak aktif. Anggota dan rapat yang dibagikan tetap tersimpan. Upgrade ke Team (Rp299rb / bulan) untuk membuka lagi undangan, berbagi rapat, dan Knowledge Base dari rapat team."
              : "Pemilik team tidak lagi berlangganan paket Team. Anggota dan rapat yang dibagikan tetap tersimpan, dan team terbuka lagi begitu pemilik mengaktifkan paketnya."
          }
          label={isOwner ? "Upgrade ke Team" : "Kembali ke Dashboard"}
          onPress={() => router.push(isOwner ? "/billing" : "/dashboard")}
          linkLabel={isOwner ? "Kelola anggota" : "Lihat anggota atau keluar dari team"}
          onLink={() => setShowTeam(true)}
        />
      )}
    </View>
  );
}
