/**
 * The same build serves two sites. With VITE_APP_MODE=admin it is the admin console
 * (admin-only login, no registration, no demo accounts); otherwise the main app.
 */
export const ADMIN_CONSOLE = import.meta.env.VITE_APP_MODE === 'admin';
