import { Feather } from "@expo/vector-icons";
import { router } from "expo-router";
import { useState } from "react";
import { ActivityIndicator, Pressable, ScrollView, StyleSheet, Switch, Text, TextInput, View } from "react-native";

import { PageHeader } from "@/components/PageHeader";
import { card, colors, radius, spacing, type } from "@/constants/theme";
import { PasswordInput } from "@/components/PasswordInput";
import { changePassword, deactivateAccount, logout as apiLogout, updateProfile } from "@/lib/api";
import { useAuth } from "@/lib/auth-context";
import { initialsOf } from "@/lib/format";
import { ConfirmModal } from "@/components/ConfirmModal";

function EditableField({ label, initialValue, keyboardType, allowEmpty, needsPassword, onSave }) {
  const [password, setPassword] = useState("");
  const [value, setValue] = useState(initialValue);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [saved, setSaved] = useState(false);
  const changed = (allowEmpty || value.trim()) && value.trim() !== initialValue;

  async function handleSave() {
    setSaving(true);
    setError("");
    setSaved(false);
    try {
      await onSave(value.trim(), password);
      setPassword("");
      setSaved(true);
    } catch (e) {
      setError(e.message || "Gagal menyimpan");
    } finally {
      setSaving(false);
    }
  }

  return (
    <View style={styles.profileField}>
      <Text style={styles.fieldLabel}>{label}</Text>
      <View style={styles.fieldRow}>
        <TextInput
          style={styles.fieldInput}
          value={value}
          onChangeText={(v) => {
            setValue(v);
            setSaved(false);
          }}
          autoCapitalize={keyboardType === "email-address" ? "none" : "sentences"}
          keyboardType={keyboardType}
          placeholderTextColor={colors.inkFaint}
        />
        <Pressable
          style={[styles.smallButton, !changed && styles.smallButtonDisabled]}
          disabled={!changed || saving}
          onPress={handleSave}
        >
          {saving ? <ActivityIndicator size="small" color={colors.ink} /> : <Text style={styles.smallButtonLabel}>Simpan</Text>}
        </Pressable>
      </View>
      {needsPassword && changed && (
        <PasswordInput
          style={styles.fieldInput}
          placeholder="Password saat ini, untuk mengganti email"
          placeholderTextColor={colors.inkFaint}
          value={password}
          onChangeText={setPassword}
        />
      )}
      {!!error && <Text style={styles.errorText}>{error}</Text>}
      {saved && <Text style={styles.savedText}>Tersimpan.</Text>}
    </View>
  );
}

function Card({ title, hint, style, action, children }) {
  return (
    <View style={[styles.card, style]}>
      <View style={styles.fieldRow}>
        <View style={{ flex: 1 }}>
          <Text style={styles.cardTitle}>{title}</Text>
          <Text style={styles.fieldHint}>{hint}</Text>
        </View>
        {action}
      </View>
      {children}
    </View>
  );
}

function ProfileCard() {
  const { user, updateUser, signOut } = useAuth();

  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [confirmPassword, setConfirmPassword] = useState("");
  const [savingPassword, setSavingPassword] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordSaved, setPasswordSaved] = useState(false);

  const [savingNotif, setSavingNotif] = useState(false);
  const [notifError, setNotifError] = useState("");
  const [confirmDeactivateOpen, setConfirmDeactivateOpen] = useState(false);
  const [deactivating, setDeactivating] = useState(false);
  const [deactivateError, setDeactivateError] = useState("");

  function handleLogout() {
    apiLogout().catch(() => {});
    signOut();
    router.replace("/login");
  }

  async function handleToggleNotif(value) {
    setSavingNotif(true);
    setNotifError("");
    try {
      const fresh = await updateProfile({ email_notifications: value });
      updateUser(fresh);
    } catch (e) {
      setNotifError(e.message || "Gagal menyimpan");
    } finally {
      setSavingNotif(false);
    }
  }

  async function handleDeactivate() {
    setDeactivating(true);
    setDeactivateError("");
    try {
      await deactivateAccount();
      signOut();
      router.replace("/login");
    } catch (e) {
      setDeactivateError(e.message || "Gagal menonaktifkan akun");
      setDeactivating(false);
    }
  }

  async function handleChangePassword() {
    setPasswordError("");
    setPasswordSaved(false);
    if (newPassword !== confirmPassword) {
      setPasswordError("Konfirmasi password baru tidak cocok");
      return;
    }
    setSavingPassword(true);
    try {
      await changePassword(currentPassword, newPassword);
      setPasswordSaved(true);
      setCurrentPassword("");
      setNewPassword("");
      setConfirmPassword("");
    } catch (e) {
      setPasswordError(e.message || "Gagal mengubah password");
    } finally {
      setSavingPassword(false);
    }
  }

  const passwords = [
    ["PASSWORD SAAT INI", currentPassword, setCurrentPassword],
    ["PASSWORD BARU (MINIMAL 8 KARAKTER)", newPassword, setNewPassword],
    ["KONFIRMASI PASSWORD BARU", confirmPassword, setConfirmPassword],
  ];

  return (
    <>
      <View style={styles.grid}>
        <Card title="Profil Saya" hint="Akun yang sedang Anda pakai." style={styles.half}>
          <View style={styles.profile}>
            <View style={styles.avatar}>
              <Text style={styles.avatarLabel}>{initialsOf(user?.name)}</Text>
            </View>
            <Text style={styles.profileName}>{user?.name}</Text>
            <Text style={styles.profileEmail}>{user?.email}</Text>
            <View style={styles.roleBadge}>
              <Text style={styles.roleBadgeLabel}>{user?.role === "super_admin" ? "Super Admin" : "User"}</Text>
            </View>
          </View>
        </Card>

        <Card title="Ubah Password" hint="Isi password saat ini, lalu password baru." style={styles.half}>
          {passwords.map(([label, value, setValue]) => (
            <View key={label} style={styles.profileField}>
              <Text style={styles.fieldLabel}>{label}</Text>
              <PasswordInput
                style={styles.fieldInput}
                value={value}
                onChangeText={(v) => {
                  setValue(v);
                  setPasswordSaved(false);
                }}
              />
            </View>
          ))}
          {!!passwordError && <Text style={styles.errorText}>{passwordError}</Text>}
          {passwordSaved && <Text style={styles.savedText}>Password berhasil diubah.</Text>}
          <View style={styles.fieldRow}>
            <Pressable
              style={[styles.smallButton, styles.smallButtonPrimary, (!currentPassword || !newPassword) && styles.smallButtonDisabled]}
              disabled={savingPassword || !currentPassword || !newPassword}
              onPress={handleChangePassword}
            >
              {savingPassword ? <ActivityIndicator size="small" color={colors.ink} /> : <Text style={styles.smallButtonLabel}>Simpan Password</Text>}
            </Pressable>
            <Pressable
              style={styles.smallButton}
              disabled={savingPassword}
              onPress={() => {
                setPasswordError("");
                setCurrentPassword("");
                setNewPassword("");
                setConfirmPassword("");
              }}
            >
              <Text style={styles.smallButtonLabel}>Batal</Text>
            </Pressable>
          </View>
        </Card>
      </View>

      <Card title="Data Diri" hint="Ubah isinya, lalu tekan Simpan di sebelah kolomnya.">
        <View style={styles.grid}>
          <View style={styles.half}>
            <EditableField label="NAMA" initialValue={user?.name || ""} onSave={(name) => updateProfile({ name }).then(updateUser)} />
          </View>
          <View style={styles.half}>
            <EditableField
              label="EMAIL"
              initialValue={user?.email || ""}
              keyboardType="email-address"
              needsPassword
              onSave={(email, current_password) => updateProfile({ email, current_password }).then(updateUser)}
            />
          </View>
        </View>
        <EditableField
          label="NOMOR TELEPON"
          initialValue={user?.phone || ""}
          keyboardType="phone-pad"
          allowEmpty
          onSave={(phone) => updateProfile({ phone }).then(updateUser)}
        />
      </Card>

      <View style={styles.grid}>
        <Card
          title="Notifikasi Email"
          hint="Kirim email tiap transkrip & ringkasan rapat selesai diproses."
          style={styles.half}
          action={
            <Switch
              value={user?.email_notifications ?? true}
              onValueChange={handleToggleNotif}
              disabled={savingNotif}
              trackColor={{ false: colors.border, true: colors.gold }}
              thumbColor={colors.white}
              activeThumbColor={colors.white}
              accessibilityLabel="Notifikasi email"
            />
          }
        >
          {!!notifError && <Text style={styles.errorText}>{notifError}</Text>}
        </Card>

        <Card title="Akun" hint="Keluar dari perangkat ini, atau nonaktifkan akun." style={styles.half}>
          <View style={styles.dangerRow}>
            <Pressable style={styles.smallButton} onPress={handleLogout}>
              <Feather name="log-out" size={13} color={colors.ink} />
              <Text style={styles.smallButtonLabel}>Keluar</Text>
            </Pressable>
            <Pressable style={styles.dangerLink} onPress={() => setConfirmDeactivateOpen(true)}>
              <Feather name="trash-2" size={13} color={colors.danger} />
              <Text style={styles.dangerLinkLabel}>Nonaktifkan Akun</Text>
            </Pressable>
          </View>
        </Card>
      </View>

      <ConfirmModal
        visible={confirmDeactivateOpen}
        title="Nonaktifkan akun?"
        body="Anda akan langsung keluar dan tidak bisa login lagi. Rapat yang sudah Anda rekam tetap tersimpan; hubungi admin kalau suatu saat ingin mengaktifkan kembali."
        error={deactivateError}
        confirmLabel="Ya, Nonaktifkan"
        busy={deactivating}
        onCancel={() => setConfirmDeactivateOpen(false)}
        onConfirm={handleDeactivate}
      />
    </>
  );
}

export default function PengaturanScreen() {
  return (
    <ScrollView style={styles.screen} contentContainerStyle={styles.scrollContent}>
      <View style={styles.content}>
        <PageHeader here="Pengaturan">
          <Text style={styles.title}>Pengaturan</Text>
          <Text style={styles.description}>Profil dan preferensi akun. Paket langganan ada di menu Billing.</Text>
        </PageHeader>
        <ProfileCard />
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  screen: { flex: 1 },
  scrollContent: { alignItems: "center", paddingVertical: spacing.lg, paddingHorizontal: spacing.lg },
  content: { gap: spacing.md, width: "100%" },
  title: { ...type.h1, fontSize: 24, color: colors.ink },
  description: { ...type.body, color: colors.inkSoft, marginTop: 2 },
  errorText: { ...type.small, color: colors.danger, marginTop: 4 },
  savedText: { ...type.small, color: colors.success, marginTop: 4 },

  grid: { flexDirection: "row", flexWrap: "wrap", gap: spacing.md },
  half: { flex: 1, minWidth: 260 },
  card: { ...card, padding: spacing.lg, gap: spacing.md },
  cardTitle: { ...type.h2, color: colors.ink },
  profile: { flex: 1, alignItems: "center", justifyContent: "center", gap: spacing.xs },
  avatar: {
    width: 112,
    height: 112,
    borderRadius: 56,
    marginBottom: spacing.sm,
    backgroundColor: colors.ink,
    alignItems: "center",
    justifyContent: "center",
  },
  avatarLabel: { color: colors.white, fontWeight: "700", fontSize: 34 },
  profileName: { ...type.bodyMedium, fontWeight: "700", fontSize: 16, color: colors.ink },
  profileEmail: { ...type.small, color: colors.inkFaint, marginTop: 1 },
  roleBadge: { backgroundColor: colors.goldSoft, borderRadius: radius.pill, paddingVertical: 3, paddingHorizontal: 10 },
  roleBadgeLabel: { ...type.small, fontWeight: "700", color: colors.goldDeep },

  profileField: { gap: 6 },
  fieldLabel: { ...type.eyebrow, color: colors.inkFaint },
  fieldRow: { flexDirection: "row", alignItems: "center", gap: spacing.sm },
  fieldInput: {
    flex: 1,
    minWidth: 0,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    backgroundColor: colors.surfaceSunken,
    paddingHorizontal: spacing.md,
    paddingVertical: 9,
    ...type.body,
    color: colors.ink,
    outlineStyle: "none",
  },
  smallButton: {
    flexDirection: "row",
    gap: 6,
    borderWidth: 1,
    borderColor: colors.border,
    borderRadius: radius.sm,
    paddingVertical: 9,
    paddingHorizontal: spacing.md,
    alignItems: "center",
    justifyContent: "center",
    backgroundColor: colors.surface,
  },
  smallButtonPrimary: { backgroundColor: colors.gold, borderColor: colors.gold },
  fieldHint: { ...type.small, color: colors.inkFaint, marginTop: 2 },
  dangerRow: { flexDirection: "row", alignItems: "center", justifyContent: "space-between" },
  dangerLink: { flexDirection: "row", alignItems: "center", gap: 6 },
  dangerLinkLabel: { ...type.small, fontWeight: "600", color: colors.danger },
  smallButtonDisabled: { opacity: 0.5 },
  smallButtonLabel: { ...type.small, fontWeight: "700", color: colors.ink },

});
