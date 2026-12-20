export type Role = "master" | "admin" | "member";
export type Permission = "memory:all" | "system:manage" | "accounts:manage";

const permissions: Record<Role, readonly Permission[]> = {
  master: ["memory:all", "system:manage", "accounts:manage"],
  admin: ["memory:all", "system:manage"],
  member: [],
};

export function permits(role: Role | undefined, permission: Permission): boolean {
  return role !== undefined && (permissions[role]?.includes(permission) ?? false);
}
