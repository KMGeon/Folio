import { toast } from "sonner";

/**
 * Short notices in the corner, callable from anywhere (event handlers, mutation callbacks), with an
 * optional second line. Error notices stay until dismissed. `<Toaster>` in the root providers shows them.
 */
export const notify = {
  success: (message: string, description?: string) => void toast.success(message, { description }),
  error: (message: string, description?: string) => void toast.error(message, { description, duration: Infinity, closeButton: true }),
};
