// Preserve every explicit restriction across legacy and current profile fields.
type Profile = { get(path: string): unknown };
const normalized = (value: unknown) => String(value).trim().toLowerCase();
const yes = ["true", "1", "yes", "y", "active", "verified"];
const no = ["false", "0", "no", "n", "inactive", "disabled", "deleted", "hidden", "archived"];

function anyOf(profile: Profile, fields: string[], values: string[]) {
  return fields.some(key => values.includes(normalized(profile.get(key))));
}

export function inactive(profile: Profile) {
  const flags = ["isDeleted", "isHidden", "isArchived", "deleted", "hidden", "archived"];
  return anyOf(profile, ["status", "accountStatus", "profileStatus", "safety.moderationStatus"],
    ["deleted", "hidden", "archived", "suspended", "banned", "disabled"]) ||
    anyOf(profile, flags.concat(flags.map(key => "userMetadata." + key)), yes);
}

export function unavailableForMatching(profile: Profile) {
  return inactive(profile) || anyOf(profile, [
    "isMatchable", "matchable", "discoverable", "isDiscoverable", "showInMatches",
    "privacy.discoverable", "privacy.isDiscoverable", "privacy.showInMatches", "matching.enabled",
    "matching.isEnabled", "matching.discoverable", "matching.isDiscoverable", "marriageProfile.discoverable",
  ], no) || anyOf(profile, [
    "matching.paused", "matchingPaused", "matchPaused", "privacy.matchingPaused",
    "privacy.discoveryPaused", "discoveryPaused",
  ], yes) || anyOf(profile, [
    "profileVisibility", "visibility", "privacy.profileVisibility", "privacy.visibility",
    "disclosure.profileVisibility", "marriageProfile.visibility",
  ], ["private", "hidden", "paused", "disabled", "unlisted", "invite_only", "wali_only"]);
}
