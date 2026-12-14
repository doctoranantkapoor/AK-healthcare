package site.akhealthcare.app;

import android.content.Context;
import android.content.SharedPreferences;

import org.json.JSONArray;
import org.json.JSONException;
import org.json.JSONObject;

import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** What the alarm keeps on this phone: its private key, the last medicine list, what rang and what was ticked. */
final class AlarmStore {
    private AlarmStore() {}

    private static SharedPreferences p(Context c) {
        return c.getApplicationContext().getSharedPreferences("ak_alarm", Context.MODE_PRIVATE);
    }

    static String token(Context c) {
        return p(c).getString("token", null);
    }

    static void setToken(Context c, String t) {
        p(c).edit().putString("token", t).remove("schedule").apply();
    }

    static JSONObject schedule(Context c) {
        String s = p(c).getString("schedule", null);
        if (s == null) return null;
        try {
            return new JSONObject(s);
        } catch (JSONException e) {
            return null;
        }
    }

    static void setSchedule(Context c, String json) {
        p(c).edit().putString("schedule", json).putLong("synced", System.currentTimeMillis()).apply();
    }

    static Set<String> codes(Context c) {
        return new HashSet<>(p(c).getStringSet("codes", new HashSet<String>()));
    }

    static void setCodes(Context c, Set<String> codes) {
        p(c).edit().putStringSet("codes", codes).apply();
    }

    private static String k(String kind, long med, String slot, String day) {
        return kind + ":" + day + ":" + med + ":" + slot;
    }

    static boolean rang(Context c, long med, String slot, String day) {
        return p(c).getBoolean(k("rang", med, slot, day), false);
    }

    static void markRang(Context c, long med, String slot, String day) {
        p(c).edit().putBoolean(k("rang", med, slot, day), true).commit();
    }

    static boolean tookHere(Context c, long med, String slot, String day) {
        return p(c).getBoolean(k("took", med, slot, day), false);
    }

    /** "✓ I took it" on this phone: remembered here at once and sent to the clinic's server (now, or later without internet). */
    static synchronized void addTaken(Context c, long med, String slot, String day) {
        JSONArray a = pending(c);
        try {
            a.put(new JSONObject().put("m", med).put("s", slot).put("d", day));
        } catch (JSONException ignored) {
        }
        p(c).edit().putBoolean(k("took", med, slot, day), true).putString("pending", a.toString()).commit();
    }

    static synchronized JSONArray pending(Context c) {
        try {
            return new JSONArray(p(c).getString("pending", "[]"));
        } catch (JSONException e) {
            return new JSONArray();
        }
    }

    static synchronized void setPending(Context c, JSONArray a) {
        p(c).edit().putString("pending", a.toString()).commit();
    }

    /** Forget "rang" and "took" marks older than two days. */
    static void prune(Context c, String today) {
        SharedPreferences.Editor e = p(c).edit();
        for (Map.Entry<String, ?> x : p(c).getAll().entrySet()) {
            String key = x.getKey();
            if ((key.startsWith("rang:") || key.startsWith("took:")) && key.length() > 15
                    && key.substring(5, 15).compareTo(minusTwo(today)) < 0) e.remove(key);
        }
        e.apply();
    }

    private static String minusTwo(String today) {
        try {
            java.util.Calendar c = java.util.Calendar.getInstance();
            c.set(Integer.parseInt(today.substring(0, 4)), Integer.parseInt(today.substring(5, 7)) - 1, Integer.parseInt(today.substring(8, 10)));
            c.add(java.util.Calendar.DAY_OF_MONTH, -2);
            return String.format(java.util.Locale.US, "%04d-%02d-%02d", c.get(java.util.Calendar.YEAR), c.get(java.util.Calendar.MONTH) + 1, c.get(java.util.Calendar.DAY_OF_MONTH));
        } catch (RuntimeException ex) {
            return "0000-00-00";
        }
    }

    static void clear(Context c) {
        p(c).edit().clear().apply();
    }
}
