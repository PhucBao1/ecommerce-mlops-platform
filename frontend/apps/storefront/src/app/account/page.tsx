import { getNotificationPreferences } from "@/lib/notifications";
import { getMyAddresses, getMyConsents, getMyProfile } from "@/lib/profile";
import { AddressBook } from "@/components/address-book";
import { MemoryConsent } from "@/components/memory-consent";
import { NotificationSettings } from "@/components/notification-settings";
import { ProfileForm } from "@/components/profile-form";

export default async function AccountPage() {
  const [profile, addresses, consents, preferences] = await Promise.all([getMyProfile(), getMyAddresses(), getMyConsents(), getNotificationPreferences()]);
  if (!profile) {
    return (
      <main className="mx-auto max-w-xl px-4 py-16 text-danger">
        Không tải được hồ sơ (service identity chưa sẵn sàng). Thử lại sau.
      </main>
    );
  }
  return (
    <main className="mx-auto max-w-xl px-4 py-10">
      <h1 className="text-2xl font-semibold">Hồ sơ của tôi</h1>
      <dl className="mt-6 grid grid-cols-[8rem_1fr] gap-y-2 text-sm">
        <dt className="text-muted">Tên đăng nhập</dt>
        <dd>{profile.username ?? "—"}</dd>
        <dt className="text-muted">Email</dt>
        <dd>{profile.email ?? "—"}</dd>
        <dt className="text-muted">Họ tên</dt>
        <dd>{profile.name ?? "—"}</dd>
        <dt className="text-muted">Vai trò</dt>
        <dd>{profile.roles.join(", ") || "—"}</dd>
      </dl>
      <p className="mt-2 text-xs text-muted">Tên, email do Keycloak quản lý; đổi ở trang tài khoản Keycloak.</p>
      <ProfileForm initial={profile} />
      <AddressBook addresses={addresses} />
      <MemoryConsent granted={consents?.agent_memory ?? false} />
      {preferences ? <NotificationSettings initial={preferences} /> : null}
    </main>
  );
}
