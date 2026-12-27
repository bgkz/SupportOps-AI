import { z } from "zod";

export const userSchema = z.object({
  id: z.uuid(),
  user_role: z.enum(["customer", "support_agent"]),
  email: z.email(),
  created_at: z.iso.datetime({ offset: true, local: true }),
  updated_at: z.iso.datetime({ offset: true, local: true }),
  email_verified_at: z.iso.datetime({ offset: true, local: true }).nullable(),
  demo_workspace_id: z.uuid().nullable().optional(),
});

export type User = z.infer<typeof userSchema>;
