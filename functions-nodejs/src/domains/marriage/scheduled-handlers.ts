import { onSchedule } from "firebase-functions/v2/scheduler";
import { republishPendingMatchingEventsHandler } from "./matching-events";
import { processPendingMatchAcceptanceNotificationsHandler } from "./match-notifications";

export const processMatchAcceptanceNotifications = onSchedule("every 5 minutes", async () => {
  await processPendingMatchAcceptanceNotificationsHandler();
});

export const republishPendingMatchingEvents = onSchedule("every 5 minutes", async () => {
  await republishPendingMatchingEventsHandler();
});
