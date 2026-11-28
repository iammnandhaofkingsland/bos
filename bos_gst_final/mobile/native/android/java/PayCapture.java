package __PKG__;

import android.content.Context;
import android.content.SharedPreferences;
import android.util.Log;

import org.json.JSONArray;
import org.json.JSONObject;

import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.Date;
import java.util.Locale;
import java.util.TimeZone;

/**
 * Holds the owner's choices (read SMS? read merchant alerts?), the private inbox link, and a small queue so a
 * payment that arrives while the shop has no internet is sent later instead of lost.
 */
public final class PayCapture {
    private PayCapture() {}

    private static final String TAG = "BOSPay";
    private static final String PREFS = "bos_pay";
    private static final int QUEUE_MAX = 300;

    static SharedPreferences prefs(Context c) {
        return c.getApplicationContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
    }

    public static boolean smsOn(Context c) { return prefs(c).getBoolean("sms", false); }
    public static boolean notificationsOn(Context c) { return prefs(c).getBoolean("notifications", false); }
    public static String inbox(Context c) { return prefs(c).getString("inbox", null); }

    public static void setInbox(Context c, String url) { prefs(c).edit().putString("inbox", url).apply(); }
    public static void set(Context c, String kind, boolean on) { prefs(c).edit().putBoolean(kind, on).apply(); }

    /** Off and forgotten: switches off, the link removed, anything still waiting deleted. */
    public static void unlink(Context c) {
        prefs(c).edit().remove("inbox").remove("queue").putBoolean("sms", false).putBoolean("notifications", false).apply();
    }

    public static int pending(Context c) {
        try { return new JSONArray(prefs(c).getString("queue", "[]")).length(); } catch (Exception e) { return 0; }
    }

    /** Called from the SMS receiver and the notification listener, on a background thread. */
    public static void submit(Context c, String text, String sender, String source, long whenMs) {
        if (!PayFilter.isUpiCredit(text)) return;
        try {
            JSONObject o = new JSONObject();
            o.put("text", PayFilter.clip(text));
            if (sender != null) o.put("sender", sender.length() > 40 ? sender.substring(0, 40) : sender);
            o.put("source", source);
            o.put("received_at", iso(whenMs));
            enqueue(c, o);
        } catch (Exception e) {
            Log.w(TAG, "could not queue a payment", e);
        }
        flushNow(c);
    }

    private static synchronized void enqueue(Context c, JSONObject o) throws Exception {
        JSONArray q = new JSONArray(prefs(c).getString("queue", "[]"));
        q.put(o);
        JSONArray keep = new JSONArray();
        for (int i = Math.max(0, q.length() - QUEUE_MAX); i < q.length(); i++) keep.put(q.get(i));
        prefs(c).edit().putString("queue", keep.toString()).apply();
    }

    /** Sends what is waiting, oldest first. Stops at the first network failure and keeps the rest. */
    public static synchronized void flushNow(Context c) {
        String url = inbox(c);
        if (url == null) return;
        try {
            JSONArray q = new JSONArray(prefs(c).getString("queue", "[]"));
            JSONArray left = new JSONArray();
            boolean offline = false;
            for (int i = 0; i < q.length(); i++) {
                if (offline) { left.put(q.get(i)); continue; }
                int code = post(url, q.getJSONObject(i).toString());
                if (code == 404) { unlink(c); return; }              // the owner removed this phone in BOS
                if (code < 0 || code == 429 || code >= 500) { offline = true; left.put(q.get(i)); }
            }
            prefs(c).edit().putString("queue", left.toString()).apply();
        } catch (Exception e) {
            Log.w(TAG, "flush failed", e);
        }
    }

    public static void flushInBackground(final Context c) {
        new Thread(() -> flushNow(c.getApplicationContext()), "bos-pay-flush").start();
    }

    static int post(String url, String json) {
        HttpURLConnection h = null;
        try {
            h = (HttpURLConnection) new URL(url).openConnection();
            h.setConnectTimeout(10000);
            h.setReadTimeout(15000);
            h.setRequestMethod("POST");
            h.setDoOutput(true);
            h.setRequestProperty("Content-Type", "application/json; charset=utf-8");
            try (OutputStream out = h.getOutputStream()) { out.write(json.getBytes(StandardCharsets.UTF_8)); }
            return h.getResponseCode();
        } catch (Exception e) {
            return -1;
        } finally {
            if (h != null) h.disconnect();
        }
    }

    static String iso(long ms) {
        SimpleDateFormat f = new SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss'Z'", Locale.US);
        f.setTimeZone(TimeZone.getTimeZone("UTC"));
        return f.format(new Date(ms > 0 ? ms : System.currentTimeMillis()));
    }
}
