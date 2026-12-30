# Matching preferences in the Swedish sandbox

Saving preferences never changes registration, attribution or consent. Open Matching preferences on the web or Settings on a configured native build. Android and iOS use `userFunctions-getPartnerPreferences` with an empty object to read only the signed-in participant’s age range, geography and revision. Before the first save the response contains `preferences: null`. Changing home city clears both relocation choices on all three clients. Returning to the original city during an edit leaves both boxes unchecked until the participant explicitly chooses them again. Failed native saves preserve the exact request for retry until the participant explicitly reloads. A stale revision requires a reload and a new review.

The signed-in participant calls `userFunctions-setPartnerPreferences` with a fresh UUID as `requestId`, the last saved `preferences.revision` as `expectedRevision` (null on first save), and the following two objects.

```json
{
  "ageRange": { "min": 26, "max": 33 },
  "geography": {
    "home": "uppsala",
    "maxDistanceKm": 25,
    "relocateTo": ["stockholm"],
    "acceptIncoming": false
  }
}
```

The server writes these fields under `USER_INFO/{uid}.preferences` with the request ID as the new revision. A retry of the same current edit is a no-op. Conflicting edits require reloading the current settings. Editing an opted-in profile replaces the refresh request in the same transaction. The service rejects late results if either person’s document version has changed. Missing or malformed preferences exclude the profile until it has valid settings.

Each successful replacement retires the previous revision in the same transaction. The server stores only a boolean marker under `USER_INFO/{uid}/RETIRED_PREFERENCE_REVISIONS/{lowercase UUID}`. It keeps no earlier age range or location there. Reusing an ID, including with different capitalization, cannot restore an older revision and make an out-of-date edit valid. A retry of the current save leaves both the profile and matching queue untouched. Returning to a previous combination of preferences requires a fresh request ID. The protection starts when a revision is replaced under this handler. Earlier superseded IDs cannot be reconstructed from current settings. Only the server can access these markers, and sandbox account cleanup deletes them.

## Age

Both private adult proofs are valid for 365 UTC dates including the verification date. A check on 29 February 2028 expires at 00:00 UTC on 28 February 2029. Renewal requires a new verification session. The public-facing account projection includes only the owner’s role, status and expiry in epoch milliseconds.

The service discards the birth date. On the verification date the completed age is exact. From the next UTC midnight a birthday may have occurred. Both the verified age and that age plus one must fit the other person’s inclusive range of 18 through 119. A member verified at 28 can meet a 28–29 preference throughout the window. A maximum of 28 excludes that member after the first day. This deliberately excludes uncertain boundary cases. The first midnight and proof expiry change the source version even without document writes. Neither age nor city preferences belong in vector metadata.

## Geography

The pilot uses city centres in Uppsala and Stockholm. The great-circle distance rounds up to 64 km. Both whole-kilometre limits (0–1000) must cover that distance. Zero means the same city. Beyond either limit, one person must explicitly choose the other’s city as a destination and the person there must accept an incoming move. Two offers to move without permission to move in do not qualify. Location comes from these settings, never from a referral, address or interview inference.

These are sandbox rules. Review the expiry window and conservative boundary exclusions before pilot recruitment. The decision service independently repeats the reciprocal preference checks before showing a proposal, recording a decision, delivering a review alert or authorizing supervised chat. Even a ranking with current version stamps and a maximum score cannot override a private limit. Repeated rows for the same person or invalid scores cannot establish a new acceptance. Video admission verifies that the approved decision still matches the same evidence revisions.
