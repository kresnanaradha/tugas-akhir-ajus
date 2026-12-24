import { Redirect } from "expo-router";
import { ScrollView, StyleSheet, Text, View } from "react-native";

import { PageHeader } from "@/components/PageHeader";
import { colors, spacing, type } from "@/constants/theme";
import { useAuth } from "@/lib/auth-context";
import { UserManagement } from "@/components/UserManagement";

export default function PenggunaScreen() {
  const { user } = useAuth();

  if (user && user.role !== "super_admin") {
    return <Redirect href="/dashboard" />;
  }

  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
      <View style={styles.content}>
        <PageHeader here="Manajemen Pengguna">
          <Text style={styles.title}>Manajemen Pengguna</Text>
          <Text style={styles.description}>Tambah pengguna, atur ulang password, dan aktifkan atau nonaktifkan akun.</Text>
        </PageHeader>
        <UserManagement currentUserId={user?.id} />
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { alignItems: "center", paddingVertical: spacing.lg, paddingHorizontal: spacing.lg },
  content: { gap: spacing.md, width: "100%" },
  title: { ...type.h1, fontSize: 24, color: colors.ink },
  description: { ...type.body, color: colors.inkSoft, marginTop: 2, maxWidth: 60 * 8 },
});
