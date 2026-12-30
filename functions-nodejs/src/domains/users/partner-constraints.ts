import { z } from "zod";

const city = z.enum(["uppsala", "stockholm"]);
const years = z.number().int().min(18).max(119);
export const constraints = z.object({
  ageRange: z.object({ min: years, max: years }).strict().refine(age => age.min <= age.max),
  geography: z.object({
    home: city,
    maxDistanceKm: z.number().int().min(0).max(1000),
    relocateTo: z.array(city).max(1),
    acceptIncoming: z.boolean(),
  }).strict().refine(geo => !geo.relocateTo.includes(geo.home)),
});

// Keep the decision check aligned with the streaming worker's legacy profile readers.
type Profile = { get(path: string): unknown };

function first(profile: Profile, paths: string[]) {
  for (const path of paths) {
    const value = profile.get(path);
    if (value !== undefined && value !== null && value !== "") return value;
  }
  return undefined;
}

function gender(raw: string) {
  const value = raw.trim().toLowerCase();
  if (["m", "man", "men"].includes(value)) return "male";
  if (["f", "woman", "women"].includes(value)) return "female";
  return value;
}

export function participantConstraints(profile: Profile, verifiedYears: number, afterMidnight: boolean) {
  const saved = constraints.safeParse(profile.get("preferences"));
  if (!saved.success || !years.safeParse(verifiedYears).success) return null;
  const self = first(profile, ["gender", "sex", "profile.gender", "personalInfo.gender",
    "marriageProfile.gender", "demographics.gender"]);
  const requested = first(profile, ["lookingFor", "looking_for", "interestedIn", "interested_in",
    "seekingGender", "seeking_gender", "preferredGender", "preferred_gender", "preferences.gender",
    "preferences.genders", "preferences.lookingFor", "matchPreferences.gender", "matchPreferences.genders",
    "marriagePreferences.gender", "marriagePreferences.genders"]);
  const list = typeof requested === "string" ? requested.split(/[,;]/) : requested ?? [];
  if (!Array.isArray(list) || list.some(item => typeof item !== "string") ||
      (self !== undefined && typeof self !== "string")) return null;
  return { ...saved.data, lower: verifiedYears, upper: verifiedYears + Number(afterMidnight),
    gender: gender(self ?? ""), lookingFor: list.map(gender).filter(Boolean) };
}

export type Constraints = NonNullable<ReturnType<typeof participantConstraints>>;

function accepts(owner: Constraints, other: Constraints) {
  return owner.ageRange.min <= other.lower && other.upper <= owner.ageRange.max &&
    (!owner.lookingFor.length || owner.lookingFor.includes(other.gender));
}

export function reciprocal(first: Constraints, second: Constraints) {
  if (!accepts(first, second) || !accepts(second, first)) return false;
  const a = first.geography;
  const b = second.geography;
  // The only intercity route in the pilot is Uppsala–Stockholm, rounded up.
  const distance = a.home === b.home ? 0 : 64;
  return distance <= Math.min(a.maxDistanceKm, b.maxDistanceKm) ||
    (a.relocateTo.includes(b.home) && b.acceptIncoming) ||
    (b.relocateTo.includes(a.home) && a.acceptIncoming);
}
