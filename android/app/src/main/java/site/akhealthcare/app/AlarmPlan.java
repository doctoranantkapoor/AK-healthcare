package site.akhealthcare.app;

import java.util.Calendar;
import java.util.Locale;
import java.util.TimeZone;

/**
 * When the medicine alarms ring. No Android classes here, so this can be tested on a computer
 * (android/AlarmPlanTest.java).
 */
final class AlarmPlan {
    static final long GRACE = 15 * 60_000L;  // a dose missed by up to 15 minutes (phone was off) still rings at once

    private AlarmPlan() {}

    /** The patient's time zone (India time when unknown). */
    static TimeZone zone(String id) {
        if (id == null || id.trim().isEmpty()) return TimeZone.getTimeZone("Asia/Kolkata");
        TimeZone z = TimeZone.getTimeZone(id);
        boolean askedGmt = id.equals("GMT") || id.equals("UTC") || id.startsWith("Etc/");
        return "GMT".equals(z.getID()) && !askedGmt ? TimeZone.getTimeZone("Asia/Kolkata") : z;
    }

    /** "08:30" -> minutes after midnight, or -1 when it is not a time. */
    static int minutes(String hhmm) {
        if (hhmm == null || !hhmm.matches("([01][0-9]|2[0-3]):[0-5][0-9]")) return -1;
        return Integer.parseInt(hhmm.substring(0, 2)) * 60 + Integer.parseInt(hhmm.substring(3));
    }

    /** The date (yyyy-MM-dd) on the patient's clock. */
    static String day(long when, String tz) {
        Calendar c = Calendar.getInstance(zone(tz));
        c.setTimeInMillis(when);
        return String.format(Locale.US, "%04d-%02d-%02d", c.get(Calendar.YEAR), c.get(Calendar.MONTH) + 1, c.get(Calendar.DAY_OF_MONTH));
    }

    /**
     * The next time this dose should ring, after {@code now}. {@code doneToday}: today's dose was ticked or has
     * already rung, so the next one is tomorrow. A dose that was due a few minutes ago and has not rung yet (the
     * phone was switched off) rings in 3 seconds. Returns -1 for a time that is not valid.
     */
    static long next(long now, String tz, String hhmm, boolean doneToday) {
        int m = minutes(hhmm);
        if (m < 0) return -1;
        Calendar c = Calendar.getInstance(zone(tz));
        c.setTimeInMillis(now);
        c.set(Calendar.HOUR_OF_DAY, m / 60);
        c.set(Calendar.MINUTE, m % 60);
        c.set(Calendar.SECOND, 0);
        c.set(Calendar.MILLISECOND, 0);
        long t = c.getTimeInMillis();
        if (!doneToday && t > now - GRACE && t <= now + 3_000L) return now + 3_000L;
        if (doneToday || t <= now) {
            c.add(Calendar.DAY_OF_MONTH, 1);
            t = c.getTimeInMillis();
        }
        return t;
    }

    /** "14:00" -> "2:00 PM" */
    static String t12(String hhmm) {
        int m = minutes(hhmm);
        if (m < 0) return hhmm == null ? "" : hhmm;
        int h = m / 60;
        return String.format(Locale.US, "%d:%02d %s", h % 12 == 0 ? 12 : h % 12, m % 60, h < 12 ? "AM" : "PM");
    }

    /** "Riya Sharma" -> "Riya"; "Dr. Anil Kapoor" -> "Dr. Anil". */
    static String firstName(String full) {
        if (full == null) return "";
        String[] w = full.trim().split("\\s+");
        if (w.length == 0 || w[0].isEmpty()) return "";
        String f = w[0].endsWith(".") && w.length > 1 ? w[0] + " " + w[1] : w[0];
        return f.length() > 24 ? f.substring(0, 24) : f;
    }
}
