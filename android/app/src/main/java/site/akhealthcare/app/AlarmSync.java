package site.akhealthcare.app;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.os.Build;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.util.HashSet;
import java.util.Set;

/**
 * Reads this patient's medicine times from the clinic's database with this phone's private key, and sets one real
 * alarm per dose on the phone. The public anon key below is the same one the website ships; the database functions
 * only answer to a phone key (alarm_schedule, alarm_taken, alarm_off in supabase/migrations/20261214190000_*).
 */
final class AlarmSync {
    static final String SB = "https://xpzrzumjjgelhknsayxg.supabase.co";
    static final String KEY = "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJpc3MiOiJzdXBhYmFzZSIsInJlZiI6InhwenJ6dW1qamdlbGhrbnNheXhnIiwicm9sZSI6ImFub24iLCJpYXQiOjE3OTM2NzQ2MTMsImV4cCI6MjEwOTI1MDYxM30.VMiOM7Eu7C491Pv_IWfD-W3nyymHrbbBe915auyrVmY";
    static final long HOUR = 60 * 60_000L;

    private AlarmSync() {}

    /** POST to a database function. Returns the answer, or null when there is no internet or the server failed. */
    static String rpc(String fn, JSONObject body, int timeoutMs) {
        HttpURLConnection h = null;
        try {
            h = (HttpURLConnection) new URL(SB + "/rest/v1/rpc/" + fn).openConnection();
            h.setConnectTimeout(timeoutMs);
            h.setReadTimeout(timeoutMs);
            h.setRequestMethod("POST");
            h.setDoOutput(true);
            h.setRequestProperty("apikey", KEY);
            h.setRequestProperty("Authorization", "Bearer " + KEY);
            h.setRequestProperty("Content-Type", "application/json");
            OutputStream o = h.getOutputStream();
            o.write(body.toString().getBytes("UTF-8"));
            o.close();
            if (h.getResponseCode() / 100 != 2) return null;
            InputStream in = h.getInputStream();
            ByteArrayOutputStream out = new ByteArrayOutputStream();
            byte[] b = new byte[8192];
            for (int n; (n = in.read(b)) > 0; ) out.write(b, 0, n);
            in.close();
            return out.toString("UTF-8");
        } catch (Exception e) {
            return null;
        } finally {
            if (h != null) h.disconnect();
        }
    }

    /** 1 = new times saved and alarms set, 0 = no internet (the last times stay), -1 = no key or this phone was removed. */
    static synchronized int refresh(Context c, int timeoutMs) {
        String tok = AlarmStore.token(c);
        if (tok == null) return -1;
        sendTicks(c, tok, timeoutMs);
        String out;
        try {
            out = rpc("alarm_schedule", new JSONObject().put("p_token", tok), timeoutMs);
        } catch (JSONException e) {
            return 0;
        }
        if (out == null) return 0;
        if (out.trim().equals("null")) {  // removed on the website, or the account was deleted
            turnOff(c, false);
            return -1;
        }
        try {
            new JSONObject(out);
        } catch (JSONException e) {
            return 0;
        }
        AlarmStore.setSchedule(c, out);
        plan(c);
        return 1;
    }

    static void refreshLater(final Context c) {
        final Context a = c.getApplicationContext();
        new Thread(new Runnable() {
            public void run() {
                refresh(a, 10_000);
            }
        }).start();
    }

    /** Ticks made on this phone, sent to the server (kept until the server has them). */
    static synchronized void sendTicks(Context c, String tok, int timeoutMs) {
        JSONArray a = AlarmStore.pending(c), left = new JSONArray();
        if (a.length() == 0) return;
        for (int i = 0; i < a.length(); i++) {
            JSONObject x = a.optJSONObject(i);
            if (x == null) continue;
            String r = null;
            try {
                r = rpc("alarm_taken", new JSONObject().put("p_token", tok).put("p_med", x.optLong("m"))
                        .put("p_slot", x.optString("s")).put("p_day", x.optString("d")), timeoutMs);
            } catch (JSONException ignored) {
            }
            if (r == null) left.put(x);
        }
        AlarmStore.setPending(c, left);
    }

    /** "✓ I took it" on the alarm. */
    static void taken(final Context c, long med, String slot) {
        if (med < 0 || slot == null) return;
        JSONObject s = AlarmStore.schedule(c);
        String tz = s == null ? null : s.optString("tz", null);
        AlarmStore.addTaken(c, med, slot, AlarmPlan.day(System.currentTimeMillis(), tz));
        final Context a = c.getApplicationContext();
        new Thread(new Runnable() {
            public void run() {
                String tok = AlarmStore.token(a);
                if (tok != null) sendTicks(a, tok, 10_000);
            }
        }).start();
    }

    static boolean doneToday(Context c, JSONObject s, long med, String slot, String today) {
        if (AlarmStore.rang(c, med, slot, today) || AlarmStore.tookHere(c, med, slot, today)) return true;
        if (!today.equals(s.optString("today"))) return false;
        JSONArray t = s.optJSONArray("taken");
        for (int i = 0; t != null && i < t.length(); i++) {
            JSONObject x = t.optJSONObject(i);
            if (x != null && x.optLong("m") == med && slot.equals(x.optString("s"))) return true;
        }
        return false;
    }

    /** The medicine with this id and time in the saved list, or null. */
    static JSONObject find(JSONObject s, long med, String slot) {
        JSONArray meds = s == null ? null : s.optJSONArray("meds");
        for (int i = 0; meds != null && i < meds.length(); i++) {
            JSONObject m = meds.optJSONObject(i);
            if (m == null || m.optLong("id") != med) continue;
            JSONArray ts = m.optJSONArray("times");
            for (int j = 0; ts != null && j < ts.length(); j++) if (slot.equals(ts.optString(j))) return m;
        }
        return null;
    }

    static PendingIntent fire(Context c, int code, long med, String slot, int flags) {
        Intent i = new Intent(c, AlarmReceiver.class).setAction(AlarmReceiver.FIRE).putExtra("m", med).putExtra("s", slot);
        return PendingIntent.getBroadcast(c, code, i, flags | PendingIntent.FLAG_IMMUTABLE);
    }

    /** Set one alarm for the next time of every dose (and an hourly check for new times). */
    static synchronized void plan(Context c) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        for (String code : AlarmStore.codes(c)) {
            PendingIntent old = fire(c, Integer.parseInt(code), 0, null, PendingIntent.FLAG_NO_CREATE);
            if (old != null) {
                am.cancel(old);
                old.cancel();
            }
        }
        PendingIntent sync = PendingIntent.getBroadcast(c, 7, new Intent(c, AlarmReceiver.class).setAction(AlarmReceiver.SYNC),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        JSONObject s = AlarmStore.schedule(c);
        Set<String> codes = new HashSet<>();
        if (s == null || AlarmStore.token(c) == null) {
            AlarmStore.setCodes(c, codes);
            am.cancel(sync);
            return;
        }
        String tz = s.optString("tz", "Asia/Kolkata");
        long now = System.currentTimeMillis();
        String today = AlarmPlan.day(now, tz);
        AlarmStore.prune(c, today);
        JSONArray meds = s.optJSONArray("meds");
        for (int i = 0; meds != null && i < meds.length(); i++) {
            JSONObject m = meds.optJSONObject(i);
            JSONArray ts = m == null ? null : m.optJSONArray("times");
            for (int j = 0; ts != null && j < ts.length(); j++) {
                long id = m.optLong("id");
                String slot = ts.optString(j);
                long at = AlarmPlan.next(now, tz, slot, doneToday(c, s, id, slot, today));
                if (at < 0) continue;
                int code = (id + "|" + slot).hashCode();
                set(c, am, at, fire(c, code, id, slot, PendingIntent.FLAG_UPDATE_CURRENT));
                codes.add(String.valueOf(code));
            }
        }
        AlarmStore.setCodes(c, codes);
        am.setInexactRepeating(AlarmManager.RTC_WAKEUP, now + HOUR, HOUR, sync);
    }

    /** A real alarm-clock alarm when the phone allows it (on the minute, even in battery saving), else a near one. */
    static void set(Context c, AlarmManager am, long at, PendingIntent pi) {
        if (Build.VERSION.SDK_INT >= 31 && !am.canScheduleExactAlarms()) {
            am.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, at, pi);
            return;
        }
        PendingIntent show = PendingIntent.getActivity(c, 8, new Intent(c, AlarmSetupActivity.class),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        am.setAlarmClock(new AlarmManager.AlarmClockInfo(at, show), pi);
    }

    /** A test alarm in a few seconds (from the alarm settings screen). */
    static void test(Context c, long inMs) {
        AlarmManager am = (AlarmManager) c.getSystemService(Context.ALARM_SERVICE);
        if (am == null) return;
        PendingIntent pi = PendingIntent.getBroadcast(c, 9, new Intent(c, AlarmReceiver.class).setAction(AlarmReceiver.TEST),
                PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        set(c, am, System.currentTimeMillis() + inMs, pi);
    }

    /** Switch the alarm off on this phone (and tell the server, when the patient asked for it here). */
    static void turnOff(Context c, boolean tellServer) {
        final String tok = AlarmStore.token(c);
        AlarmStore.setToken(c, null);
        plan(c);
        AlarmStore.clear(c);
        AlarmRing.stop(c);
        if (tellServer && tok != null) {
            new Thread(new Runnable() {
                public void run() {
                    try {
                        rpc("alarm_off", new JSONObject().put("p_token", tok), 10_000);
                    } catch (JSONException ignored) {
                    }
                }
            }).start();
        }
    }

    /** Next alarm, for the settings screen: "Metformin 500 · 2:00 PM" (null when none). */
    static String nextLine(Context c) {
        JSONObject s = AlarmStore.schedule(c);
        if (s == null) return null;
        String tz = s.optString("tz", "Asia/Kolkata");
        long now = System.currentTimeMillis(), best = Long.MAX_VALUE;
        String today = AlarmPlan.day(now, tz), line = null;
        JSONArray meds = s.optJSONArray("meds");
        for (int i = 0; meds != null && i < meds.length(); i++) {
            JSONObject m = meds.optJSONObject(i);
            JSONArray ts = m == null ? null : m.optJSONArray("times");
            for (int j = 0; ts != null && j < ts.length(); j++) {
                String slot = ts.optString(j);
                long at = AlarmPlan.next(now, tz, slot, doneToday(c, s, m.optLong("id"), slot, today));
                if (at > 0 && at < best) {
                    best = at;
                    line = m.optString("name") + " · " + AlarmPlan.t12(slot)
                            + (AlarmPlan.day(at, tz).equals(today) ? "" : " (tomorrow · कल)");
                }
            }
        }
        return line;
    }
}
