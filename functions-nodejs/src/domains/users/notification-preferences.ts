import { z } from "zod";
import { HttpsError } from "firebase-functions/v2/https";

const range = z.object({ start: z.number().finite(), end: z.number().finite() }).strict();
const toggle = z.boolean().optional();
const preferences = z.object({
  enabled: toggle,
  matchAccepted: toggle,
  activeHours: z.object({
    periods: z.array(range.extend({ label: z.string().trim().max(80).optional() })).max(48),
  }).strict().optional(),
  availableDays: z.object({
    sunday: toggle, monday: toggle, tuesday: toggle, wednesday: toggle,
    thursday: toggle, friday: toggle, saturday: toggle,
  }).strict().optional(),
  availableHours: z.record(z.string().regex(/^[a-zA-Z0-9_-]{1,32}$/)
    .refine(key => !(key in Object.prototype)), range).optional(),
}).strict().refine(value => Object.keys(value).length > 0);

const patch = z.object({ notification: z.object({ preferences }).strict() }).strict();

export function notificationChanges(input: unknown) {
  const parsed = patch.safeParse(input);
  if (!parsed.success) throw new HttpsError("invalid-argument", "Invalid notification preferences.");
  return parsed.data;
}
